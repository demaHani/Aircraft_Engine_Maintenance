# Wiring: creates every repository and service once and returns the Container that routes and the command-line tool use.
# This is the only file that knows which concrete class implements each dependency (dependency injection).

# Lets type hints such as `Narrator | None` be written in the modern form on any Python 3 version.
from __future__ import annotations

# `dataclass` writes the constructor and helper methods for the Container class below.
from dataclasses import dataclass

# Imports the Groq language-model class (app/ai/groq_narrator.py). The leading dot means "inside this same package (app)".
from .ai.groq_narrator import GroqNarrator
# The real AI runner that loads the two model files and makes predictions.
from .ai.model_runner import XGBoostIsolationRunner
# The contracts (interfaces) the AI runner and the narrator must follow. Used only for type hints.
from .ai.types import ModelRunner, Narrator
# The Settings class holding every configuration value.
from .config import Settings
# The database interface and its SQLite implementation.
from .db.database import Database, SqliteDatabase
# The function that creates or updates the tables at start-up.
from .db.migrations import migrate
# The class that sends alert e-mails (only active when SMTP is configured).
from .notifications.channels import SmtpEmailChannel
# Repository classes: each one contains the SQL for one kind of record.
from .repositories.alerts import AlertRepository, AlertRuleRepository, DeliveryRepository
# Repositories for analysis results and for the background analysis jobs.
from .repositories.analyses import AnalysisJobRepository, AnalysisRepository
# Repository for the audit log (who did what, and when).
from .repositories.audit import AuditRepository
# Repository for uploaded sensor-data batches.
from .repositories.batches import BatchRepository
# Repository for engines and their sensor readings.
from .repositories.engines import EngineRepository
# Repository for the maintenance log.
from .repositories.maintenance import MaintenanceRepository
# Repository for stored PDF report records.
from .repositories.reports import ReportRepository
# Repositories for the sign-in throttle (failed-login counts) and for revoked sign-in tokens.
from .repositories.sessions import LoginThrottleRepository, RevokedTokenRepository
# Repository for user accounts.
from .repositories.users import UserRepository
# Creates and checks the signed sign-in tokens.
from .security.tokens import TokenService
# Service classes: the business logic, one class per area.
from .services.alert_service import AlertService
# Runs the AI and the rule layer on engines and saves the assessments.
from .services.analysis_service import AnalysisService
# Sign-in, sign-out and token checks.
from .services.auth_service import AuthService
# The CSV upload workflow: validation, import and automatic analysis.
from .services.batch_service import BatchService
# Engine pages: details, sensor history and analysis history.
from .services.engine_service import EngineService
# Rewrites the explanation text with the language model, once per analysis.
from .services.explanation_service import ExplanationService
# Fleet overview and fleet-wide re-analysis.
from .services.fleet_service import FleetService
# The maintenance log logic.
from .services.maintenance_service import MaintenanceService
# Background-work helpers: the gate that allows one bulk job at a time, the task-runner contract, and the thread runner.
from .services.processing import ProcessingGate, TaskRunner, ThreadTaskRunner
# PDF report creation.
from .services.report_service import ReportService
# Platform status for administrators.
from .services.system_service import SystemService
# Account management: create, edit, enable and disable users.
from .services.user_service import UserService


# Returns the Groq language model, or None when no API key is configured.
def build_language_model(settings: Settings) -> Narrator | None:
    """The Groq language model when an API key is configured; without one, analyses keep their built-in wording."""
    # `not` inverts a value. An empty key is "false", so `not ""` is True.
    if not settings.groq_api_key:
        # None means "no language model": the built-in wording is used instead.
        return None
    # Create the real Groq client from the four settings it needs.
    return GroqNarrator(settings.groq_api_key, settings.groq_model, settings.groq_base_url, settings.groq_timeout_seconds)


# @dataclass writes __init__ from the annotated fields below, so Container(settings=..., db=...) works.
@dataclass
class Container:
    """All services of one running backend. API code reads them as services().<name>."""
    # Each line is `name: type`. The type is a hint for readers and tools; each field holds one object.
    # Settings: the configuration values, the first field.
    settings: Settings
    # Database: the object that runs SQL, shared by all repositories.
    db: Database
    runner: ModelRunner               # the AI models (XGBoost + Isolation Forest)
    auth: AuthService                 # sign-in, tokens, sign-out
    users: UserService                # accounts and roles
    engines: EngineService            # engine pages: details, telemetry, history
    analysis: AnalysisService         # runs the AI and the rule layer and saves assessments
    explanations: ExplanationService  # Groq rewrite of the explanation text
    fleet: FleetService               # fleet overview and fleet-wide re-analysis
    batches: BatchService             # CSV upload, validation, import, automatic analysis
    maintenance: MaintenanceService   # maintenance log
    alerts: AlertService              # alert rules, alerts, notifications, e-mail
    reports: ReportService            # PDF reports
    system: SystemService             # platform status for administrators

    # Runs the start-up preparation steps in a fixed order. Called once by create_app().
    def initialize(self) -> None:
        """Make the database ready: schema, required configuration, and recovery of work a restart interrupted.
        Fleet data is never created here; it only arrives through uploaded sensor-data batches."""
        # Step 1: create the tables, or add the missing parts, by running the migration files.
        migrate(self.db)                  # create/upgrade tables (db/migrations/*.sql)
        # Step 2: insert the two default alert rules, but only on a brand-new installation.
        self.alerts.ensure_default_rules()  # a new installation gets the two default alert rules
        # Step 3: batches that were still running when the server stopped are marked failed (and can be retried).
        self.batches.recover_interrupted()  # batches cut off by a restart are marked failed (retryable)
        # Step 4: the same recovery for fleet-wide analysis runs.
        self.fleet.recover_interrupted()    # same for fleet-wide analysis runs


# Creates every part of the backend in the right order and returns the Container.
def build_container(settings: Settings, *, db: Database | None = None, runner: ModelRunner | None = None,
                    language_model: Narrator | None = None, tasks: TaskRunner | None = None) -> Container:
    """Create every part once, in dependency order (a part is built before the parts that use it)."""
    # Pluggable parts: production builds the real ones; tests pass replacements.
    # `db or X` uses the given database when there is one (tests), otherwise it builds the SQLite one.
    db = db or SqliteDatabase(settings.database_path)
    # Use the given AI runner, or build the real one that will load the two model files (loading happens later, on first use).
    runner = runner or XGBoostIsolationRunner(settings.rul_model_path, settings.anomaly_model_path)
    # Use the given narrator, or build the Groq one when a key exists (None otherwise).
    language_model = language_model or build_language_model(settings)
    # Use the given task runner, or the one that starts background threads.
    tasks = tasks or ThreadTaskRunner()  # runs long jobs in a background thread

    # Repositories: one per kind of record. Each only talks SQL to the database.
    # Each repository receives the same `db` object; repositories do not know about each other.
    users, engines, analyses, batches = UserRepository(db), EngineRepository(db), AnalysisRepository(db), BatchRepository(db)
    # Job, maintenance and audit repositories are created in the same way.
    jobs, maintenance_repo, audit = AnalysisJobRepository(db), MaintenanceRepository(db), AuditRepository(db)
    # The e-mail sender reads the SMTP settings; it does nothing when SMTP is not configured.
    email = SmtpEmailChannel(settings)
    # The gate needs the batch and job repositories to check whether a bulk job is already running.
    gate = ProcessingGate(batches, jobs)  # allows only one batch OR fleet run at a time

    # Services that other services depend on are created first (alerts, then analysis, then batches and fleet).
    # Each service is handed the objects listed in its constructor.
    alerts = AlertService(db, AlertRuleRepository(db), AlertRepository(db), DeliveryRepository(db), users, audit, email)
    # The analysis service needs the alert service, so it is created after it.
    analysis = AnalysisService(db, engines, analyses, batches, runner, alerts, audit, settings)
    # The engine service reads engine pages; it needs no alerts.
    engine_service = EngineService(engines, analyses, batches, maintenance_repo)
    # The token service signs and checks sign-in tokens with the secret key.
    tokens = TokenService(settings.secret_key, settings.token_ttl_minutes)
    # Build the Container. Keyword arguments (name=value) make it clear which object goes into which field.
    return Container(
        settings=settings, db=db, runner=runner,
        auth=AuthService(users, LoginThrottleRepository(db), RevokedTokenRepository(db), audit, tokens, settings),
        users=UserService(db, users, audit, settings), engines=engine_service, analysis=analysis,
        explanations=ExplanationService(db, analyses, engines, audit, language_model),
        fleet=FleetService(db, engines, analyses, batches, jobs, analysis, alerts, audit, gate, tasks),
        batches=BatchService(db, batches, engines, analysis, alerts, audit, gate, tasks, settings),
        maintenance=MaintenanceService(db, engines, maintenance_repo, audit), alerts=alerts,
        reports=ReportService(db, engine_service, analyses, maintenance_repo, ReportRepository(db), audit),
        system=SystemService(db, runner, email, settings, users, engines, batches, analyses),
    )
