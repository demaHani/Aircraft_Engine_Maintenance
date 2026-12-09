# The alert engine: decides which rules fire, creates alerts, delivers them to inboxes and (optionally) e-mail, and handles acknowledgement and read state.
# E-mail is sent after the database commit, so a mail-server problem can never undo or delay a saved analysis.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `logging` writes warnings, for example when an e-mail could not be sent.
import logging

# new_id makes unique ids; now_iso gives the current time as text.
from ..clock import new_id, now_iso
# The database object, used for transactions.
from ..db.database import Database
# The fixed alert rules used when a new installation starts.
from ..domain.defaults import DEFAULT_ALERT_RULES
# The allowed risk and role texts, and the RiskLevel and Role enums.
from ..domain.enums import RISK_VALUES, ROLE_VALUES, RiskLevel, Role
# The largest remaining life the RUL model predicts (125 cycles), the upper limit of an RUL threshold.
from ..domain.scoring import RUL_CAP
# Errors: Conflict (409), NotFound (404), ValidationError (422).
from ..errors import Conflict, NotFound, ValidationError
# The e-mail sender contract.
from ..notifications.channels import EmailChannel
# The repositories this service uses.
from ..repositories.alerts import AlertRepository, AlertRuleRepository, DeliveryRepository
# The audit trail repository.
from ..repositories.audit import AuditRepository
# The user repository: finds the people who receive each alert.
from ..repositories.users import UserRepository
# Writes "1 engine" or "3 engines", and rounds whole numbers as the page does, in the messages below.
from ..wording import plural, whole
# The summary of a whole run: number of analysed engines, failures, attention list, and so on.
from .outcomes import RunSummary

# A logger for this module.
log = logging.getLogger(__name__)
# People who act on fleet results receive the summary of each batch or fleet run.
FLEET_ROLES = [Role.SUPERVISOR.value, Role.ENGINEER.value]
# A summary names at most this many engines.
MAX_NAMED_ENGINES = 10
# The whole-number range of each numeric rule, and how messages name its threshold. A Health Score runs from 0 to 100
# and the RUL model predicts at most RUL_CAP cycles, so a threshold beyond either range would fire on every analysis.
THRESHOLD_RANGES = {"health_below": (1, 100, "A Health Score threshold"),
                    "rul_below": (1, int(RUL_CAP), "An RUL threshold (in cycles)")}


# Writes the sentence that names the sensor contributing most to an assessment.
def sensor_attribution(factors: list[dict]) -> str:
    """Name the sensor that contributed most to the assessment, when one passed the explanation significance
    threshold. It is a model attribution, so it is never worded as a diagnosed fault."""
    # No significant factor: nothing to add.
    if not factors:
        # No summary text: nothing to add.
        return ""
    # The first factor is the strongest one, because the list is sorted by impact.
    top = factors[0]
    # A negative impact lowers the RUL (bad); a positive one raises it.
    direction = "lowering" if top["rulImpact"] < 0 else "raising"
    # An f-string sentence: abs() drops the minus sign, and :.1f shows one decimal place.
    return (f"{top['name']} ({top['symbol']}) was the largest contributor to this assessment ({direction} the "
            f"estimated RUL by {abs(top['rulImpact']):.1f} cycles). This is a model attribution, not a confirmed fault.")


# A measured value for an alert sentence: a whole number, unless rounding would make it look equal to the threshold it
# is below (a Health Score of 34.53 must not read "35, below the alert threshold of 35"); then its stored decimals.
def _below(value: float, threshold: float) -> str:
    # The value rounded to a whole number, as the rest of AeroGuard shows it.
    rounded = whole(value)
    # Keep it while it is still below the threshold; otherwise write the stored value without trailing zeros.
    return str(rounded) if rounded < threshold else f"{value:.2f}".rstrip("0").rstrip(".")


# Builds the sentence that summarises a whole batch or fleet run.
def run_summary_message(headline: str, s: RunSummary) -> str:
    """The summary sentence people receive, e.g. "Batch B-014 completed. 50 engines analysed. 8 need attention
    (3 Critical, 5 High): FD001_7, ... 2 new alerts."."""
    # Start with the headline and the number of analysed engines; `parts` collects the sentences.
    parts = [headline, f"{plural(s.analyzed, 'engine')} analysed."]
    # When some engines are High or Critical, name them.
    if s.attention:
        # Count the Critical ones; the rest of the attention list is High.
        critical = sum(1 for _, risk in s.attention if risk == RiskLevel.CRITICAL.value)
        # Join the first ten engine names with commas.
        names = ", ".join(engine for engine, _ in s.attention[:MAX_NAMED_ENGINES])
        # When there are more than ten, say how many are not listed.
        if len(s.attention) > MAX_NAMED_ENGINES:
            # Append the count of unlisted engines.
            names += f" and {len(s.attention) - MAX_NAMED_ENGINES} more"
        # Grammar: "1 needs attention", but "2 need attention".
        verb = "needs" if len(s.attention) == 1 else "need"
        # Add the attention sentence with the Critical and High split.
        parts.append(f"{len(s.attention)} {verb} attention ({critical} Critical, {len(s.attention) - critical} High): "
                     f"{names}.")
    # Analysed engines but nothing at High or Critical: say so.
    elif s.analyzed:
        # Reassure the reader.
        parts.append("None is at High or Critical risk.")
    # The number of new alerts raised by the run.
    parts.append(f"{plural(s.new_alerts, 'new alert')}.")
    # Failed analyses are mentioned only when there were some.
    if s.failed:
        # Add the failure sentence.
        parts.append(f"{plural(s.failed, 'analysis', 'analyses')} failed.")
    # Engines with too few cycles are mentioned only when there were some.
    if s.insufficient:
        # Grammar for the verb.
        verb = "needs" if s.insufficient == 1 else "need"
        # Add the sentence about engines needing more cycles.
        parts.append(f"{plural(s.insufficient, 'engine')} {verb} more recorded cycles before an assessment.")
    # Join all the sentences with a space.
    return " ".join(parts)


# Chooses the severity of the summary notification: the most serious risk found, or High when something failed.
def _summary_severity(s: RunSummary) -> str:
    # A set of all risk texts found in the attention list.
    risks = {risk for _, risk in s.attention}
    # Any Critical engine makes the whole summary Critical.
    if RiskLevel.CRITICAL.value in risks:
        # Return Critical.
        return RiskLevel.CRITICAL.value
    # High engines, or any failure, make it High.
    if RiskLevel.HIGH.value in risks or s.failed:
        # Return High.
        return RiskLevel.HIGH.value
    # Otherwise the summary is Low.
    return RiskLevel.LOW.value


# The alert service. Created once by container.py and shared by the analysis, batch and fleet services.
class AlertService:
    # Receives every repository and helper it needs.
    def __init__(self, db: Database, rules: AlertRuleRepository, alerts: AlertRepository,
                 deliveries: DeliveryRepository, users: UserRepository, audit: AuditRepository, email: EmailChannel):
        # Keep the database and the alert repositories (the two-variable lines save typing).
        self._db, self._rules, self._alerts = db, rules, alerts
        # Keep the delivery repository, the user repository, the audit trail, and the e-mail channel.
        self._deliveries, self._users, self._audit, self._email = deliveries, users, audit, email

    # ------------------------------------------------------------------ rules
    # Inserts the two default rules, but only into an empty rules table.
    def ensure_default_rules(self) -> int:
        # Rules already exist: keep the administrator's version and add nothing.
        if self._rules.count() > 0:
            # Report that zero rules were added.
            return 0
        # Insert each default rule with a new id, a creation time, and enabled set to True.
        # `{**rule, ...}` copies the rule's fields and adds the extra ones.
        for rule in DEFAULT_ALERT_RULES:
            # Store the rule.
            self._rules.insert({**rule, "id": new_id(), "created_at": now_iso(), "enabled": True})
        # Report how many rules were added.
        return len(DEFAULT_ALERT_RULES)

    # All rules, for the administrator's rule editor.
    def list_rules(self) -> list[dict]:
        # Read every rule.
        return self._rules.list_all()

    # Changes a rule after checking every requested change.
    def update_rule(self, actor: dict, rule_id: str, changes: dict) -> dict:
        # The rule must exist.
        rule = self._rules.get(rule_id)
        # Not found: refuse with 404.
        if rule is None:
            # The rule does not exist: refuse with 404.
            raise NotFound("Alert rule not found.")
        # Collect the validated changes here.
        fields: dict = {}
        # Enabled: any value is converted to True or False.
        if "enabled" in changes:
            # Store the switch as a true or false value.
            fields["enabled"] = bool(changes["enabled"])
        # Threshold: only for the two rule types that have one, and a whole number within that rule type's range.
        if "threshold" in changes:
            # The allowed range of this rule type, or None when the rule has no threshold.
            limits = THRESHOLD_RANGES.get(rule["rule_type"])
            # Refuse the threshold for rule types that do not use one.
            if limits is None:
                # Only the two threshold rules have a number to change.
                raise ValidationError("This rule type has no numeric threshold.")
            # The lowest and highest allowed values, and how the message names this threshold.
            low, high, label = limits
            # The requested threshold value.
            threshold = changes["threshold"]
            # isinstance checks the type (True and False are numbers in Python, so they are refused separately);
            # is_integer() is false for 35.5, and also for infinity and NaN.
            if (not isinstance(threshold, (int, float)) or isinstance(threshold, bool)
                    or not float(threshold).is_integer() or not low <= threshold <= high):
                # Refuse anything else, naming the allowed range.
                raise ValidationError(f"{label} must be a whole number from {low} to {high}.")
            # Store the threshold as a decimal number.
            fields["threshold"] = float(threshold)
        # Minimum risk: only for risk rules, and the value must be a valid risk level.
        if "min_risk" in changes:
            # Refuse a minimum risk on other rule types, or an unknown risk text.
            if rule["rule_type"] != "risk_at_least" or changes["min_risk"] not in RISK_VALUES:
                # The minimum risk applies only to risk rules, and must be a valid level.
                raise ValidationError("min_risk is only valid for risk rules and must be Low, Medium, High or Critical.")
            # Keep the new minimum risk.
            fields["min_risk"] = changes["min_risk"]
        # Severity: must be a valid risk level word.
        if "severity" in changes:
            # Refuse an unknown severity word.
            if changes["severity"] not in RISK_VALUES:
                # The severity must be a valid risk level.
                raise ValidationError("Severity must be Low, Medium, High or Critical.")
            # Keep the new severity.
            fields["severity"] = changes["severity"]
        # Recipients: a non-empty list of valid roles; sorted(set(...)) removes duplicates and sorts the list.
        if "recipient_roles" in changes:
            # The requested list of roles.
            roles = changes["recipient_roles"]
            # Refuse anything that is not a non-empty list of allowed roles.
            if (not isinstance(roles, list) or not roles or any(r not in ROLE_VALUES for r in roles)):
                # Recipients must be a non-empty list of valid roles.
                raise ValidationError("Recipients must be a non-empty list of valid roles.")
            # Keep the list, without duplicates and in order.
            fields["recipient_roles"] = sorted(set(roles))
        # Nothing valid was supplied.
        if not fields:
            # Nothing valid was given: refuse.
            raise ValidationError("No changes were provided.")
        # Save the change and its audit record together.
        with self._db.transaction():
            # Apply the changes, recording who changed the rule and when.
            self._rules.update(rule_id, fields, now_iso(), actor["id"])
            # Audit the change with the new values.
            self._audit.record("alert_rule.updated", actor, "alert_rule", rule_id, fields)
        # Return the rule as it is now.
        return self._rules.get(rule_id)

    # ------------------------------------------------------------------ evaluation
    # Checks one rule against one analysis. Returns the alert text when the rule fires, otherwise None.
    @staticmethod
    def _condition(rule: dict, analysis: dict) -> str | None:
        """The alert condition text when the rule fires, otherwise None."""
        # The rule type decides which test is applied.
        kind = rule["rule_type"]
        # Health Score below the threshold.
        if kind == "health_below" and analysis["health_score"] < rule["threshold"]:
            # The score as shown (never rounded up to the threshold it is below) and the threshold (35, not 35.0).
            score, limit = _below(analysis["health_score"], rule["threshold"]), f"{rule['threshold']:g}"
            # Return the alert text naming the score and the threshold.
            return f"Health Score dropped to {score}/100, below the alert threshold of {limit}."
        # Remaining life below the threshold.
        if kind == "rul_below" and analysis["rul"] < rule["threshold"]:
            # The remaining life as shown (never rounded up to the threshold it is below) and the threshold.
            rul, limit = _below(analysis["rul"], rule["threshold"]), f"{rule['threshold']:g}"
            # Return the alert text naming the RUL and the threshold, each with "cycle" or "cycles".
            return f"Estimated RUL is {plural(rul, 'cycle')}, below the alert threshold of {plural(limit, 'cycle')}."
        # The risk level is at least the rule's minimum, compared by severity rank.
        if kind == "risk_at_least" and RiskLevel(analysis["risk"]).rank >= RiskLevel(rule["min_risk"]).rank:
            # Return the alert text naming the risk, RUL and Health Score.
            return (f"{analysis['risk']} risk classification. Estimated RUL is {plural(whole(analysis['rul']), 'cycle')} "
                    f"and Health Score is {whole(analysis['health_score'])}/100.")
        # An anomaly was flagged.
        if kind == "anomaly_detected" and analysis["anomaly_flag"]:
            # Return the anomaly text.
            return "Abnormal operating behaviour was detected in the latest sensor readings."
        # No condition matched.
        return None

    # Checks every enabled rule against a new analysis and creates the alerts that fire.
    def evaluate(self, analysis: dict) -> list[dict]:
        """Create an alert for every enabled rule the analysis triggers. Runs inside the caller's transaction.

        While an engine has an open (unacknowledged) alert for a rule, no duplicate is raised; a unique index makes
        that hold even for simultaneous analyses. Returns the new alerts with the e-mail work still to do.
        """
        # The attribution sentence about the top sensor (empty when there is none).
        attribution = sensor_attribution(analysis.get("factors") or [])
        # The alerts created in this call.
        created: list[dict] = []
        # Check every enabled rule.
        for rule in self._rules.list_enabled():
            # The alert text, or None when the rule does not fire.
            condition = self._condition(rule, analysis)
            # The rule did not fire: go on to the next rule.
            if condition is None:
                # This rule already raised an open alert for the engine: skip it.
                continue
            # Build the alert row. The message is the condition text followed by the attribution sentence.
            alert = {"id": new_id(), "rule_id": rule["id"], "engine_id": analysis["engine_id"],
                     "analysis_id": analysis["id"], "kind": "engine", "severity": rule["severity"],
                     "message": f"{condition} {attribution}".strip(), "created_at": now_iso()}
            # False means this rule already has an open alert for this engine, so skip it.
            if not self._alerts.insert(alert):  # False = this rule already has an open alert for this engine
                # The recipient is not in the list: move on.
                continue
            # Deliver to the inboxes, and remember who should also receive an e-mail.
            created.append({**alert, "pending_email": self._deliver_in_app(alert["id"], rule["recipient_roles"])})
        # Return the alerts created in this call.
        return created

    # Raises a platform alert that goes to administrators.
    def raise_system_alert(self, severity: str, message: str) -> None:
        """Platform events (an AI engine failure, for example) go to administrators."""
        # Send the message to the administrator role only.
        self._raise("system", severity, message, [Role.ADMIN.value])

    # Sends the summary notification of a batch or fleet run.
    def notify_run_summary(self, headline: str, summary: RunSummary, *, batch_id: str | None = None) -> None:
        """One notification (and one e-mail per recipient) for a whole batch or fleet run, instead of an e-mail per
        engine alert. Engine alerts are still created in-app; failures are also reported to administrators."""
        # One summary alert for supervisors and engineers.
        self._raise("system", _summary_severity(summary), run_summary_message(headline, summary), FLEET_ROLES,
                    batch_id=batch_id)
        # Failures are also reported to administrators, in a separate alert.
        if summary.failed:
            # Words for the failed count, for example "2 engine analyses".
            failed = plural(summary.failed, "engine analysis", "engine analyses")
            # Raise the High-severity failure alert for administrators.
            self.raise_system_alert(RiskLevel.HIGH.value, f"{headline} {failed} failed. {summary.first_error or ''}".strip())

    # Creates a system alert and delivers it in the same transaction, then sends e-mails after the commit.
    def _raise(self, kind: str, severity: str, message: str, roles: list[str], *, batch_id: str | None = None) -> None:
        # Save the alert and its in-app deliveries together.
        with self._db.transaction():
            # The new alert row.
            alert = {"id": new_id(), "kind": kind, "severity": severity, "message": message, "batch_id": batch_id,
                     "created_at": now_iso()}
            # Store the alert.
            self._alerts.insert(alert)
            # Deliver it in-app and keep the recipients who should also get an e-mail.
            pending = self._deliver_in_app(alert["id"], roles)
        # E-mails are attempted only after the transaction has been saved.
        self.send_emails([{**alert, "pending_email": pending}])

    # Puts the alert into the inbox of every active user with one of the roles.
    def _deliver_in_app(self, alert_id: str, roles: list[str]) -> list[dict]:
        """Put the alert in every recipient's inbox. Returns who should also get an e-mail (none if SMTP is off)."""
        # Active users with one of the given roles.
        recipients = self._users.list_active_by_roles(roles)
        # Go through each recipient.
        for user in recipients:
            # One in-app delivery per recipient, marked "delivered".
            self._deliveries.insert({"id": new_id(), "alert_id": alert_id, "recipient_id": user["id"],
                                     "channel": "in_app", "status": "delivered", "delivered_at": now_iso()})
        # Return the recipients for e-mail only when e-mail is switched on; otherwise an empty list.
        return recipients if self._email.enabled else []

    # ------------------------------------------------------------------ e-mail (after commit)
    # Sends the e-mails and records the result of each one.
    def send_emails(self, created: list[dict]) -> None:
        """Attempt e-mail delivery and record the outcome per recipient. Never raises."""
        # Handle each alert that has e-mails waiting.
        for alert in created:
            # The subject line: the severity, plus the engine id when there is one.
            subject = f"[AeroGuard] {alert['severity']} alert" + (f" · {alert['engine_id']}" if alert.get("engine_id") else "")
            # Handle each recipient who should get this alert by e-mail.
            for user in alert.get("pending_email", []):
                # Start by assuming success.
                status, detail = "delivered", None
                # No address on the account: skip it and say why.
                if not user.get("email"):
                    # Recipient has no e-mail address: record it as skipped.
                    status, detail = "skipped", "Recipient has no e-mail address."
                # There is an address: try to send.
                else:
                    # Try to send the e-mail; any failure is recorded instead of raised.
                    try:
                        # Send the message through the e-mail channel.
                        self._email.send(user["email"], subject, alert["message"])
                    # Any failure (network, login, refused address) is recorded, never raised.
                    except Exception as exc:  # network, auth, refused recipient...
                        # Log a warning with the reason.
                        log.warning("E-mail delivery to %s failed: %s", user["username"], exc)
                        # Keep the failure reason (shown to administrators only), cut to 200 characters.
                        status, detail = "failed", str(exc)[:200]  # shown to administrators only
                # Record the outcome for this recipient.
                self._deliveries.insert({"id": new_id(), "alert_id": alert["id"], "recipient_id": user["id"],
                                         "channel": "email", "status": status, "detail": detail,
                                         "delivered_at": now_iso()})

    # ------------------------------------------------------------------ inbox
    # The newest notifications of a user.
    def inbox(self, user: dict, limit: int) -> list[dict]:
        # Read this user's `limit` newest in-app deliveries with their alert details.
        return self._deliveries.inbox(user["id"], limit)

    # The total and unread counts of a user's whole inbox.
    def inbox_counts(self, user: dict) -> dict:
        # Count every in-app notification of this user, and the unread ones.
        return self._deliveries.inbox_counts(user["id"])

    # Marks one notification as read. Only its recipient may do it.
    def mark_read(self, user: dict, delivery_id: str) -> None:
        # Look up the notification.
        delivery = self._deliveries.get(delivery_id)
        # A notification that does not exist, or belongs to someone else, is reported as not found.
        if delivery is None or delivery["recipient_id"] != user["id"]:
            # The notification does not exist or belongs to someone else: refuse.
            raise NotFound("Notification not found.")
        # Set its read time to now.
        self._deliveries.mark_read(delivery_id, user["id"], now_iso())

    # Marks all of the user's notifications as read.
    def mark_all_read(self, user: dict) -> None:
        # Set the read time on every unread notification of this user.
        self._deliveries.mark_all_read(user["id"], now_iso())

    # Acknowledges an alert. Only someone who received it may do so, and only once.
    def acknowledge(self, user: dict, alert_id: str) -> dict:
        # Look up the alert.
        alert = self._alerts.get(alert_id)
        # Not found: refuse with 404.
        if alert is None:
            # The alert does not exist: refuse with 404.
            raise NotFound("Alert not found.")
        # Someone who did not receive this alert is told it does not exist, so they learn nothing.
        if not self._deliveries.has_delivery(alert_id, user["id"]):
            # Someone who did not receive this alert is told it does not exist.
            raise NotFound("Alert not found.")
        # Record the acknowledgement and its audit entry together.
        with self._db.transaction():
            # acknowledge returns False when the alert was already acknowledged.
            if not self._alerts.acknowledge(alert_id, user["id"], user["name"], now_iso()):
                # Refuse the second acknowledgement.
                raise Conflict("This alert has already been acknowledged.")
            # Audit who acknowledged which alert, naming the engine.
            self._audit.record("alert.acknowledged", user, "alert", alert_id, {"engine": alert["engine_id"]})
        # Return the alert as it is now.
        return self._alerts.get(alert_id)

    # ------------------------------------------------------------------ administration
    # The newest alerts with their delivery counts (the administrator's alert log).
    def recent_alerts(self, limit: int = 50) -> list[dict]:
        # Read up to `limit` alerts, each with its per-channel counts.
        return self._alerts.recent_with_delivery_totals(limit)

    # The delivery list of one alert, one row per recipient.
    def delivery_status(self, alert_id: str) -> list[dict]:
        # The alert must exist.
        if self._alerts.get(alert_id) is None:
            # The alert does not exist: refuse with 404.
            raise NotFound("Alert not found.")
        # Return every delivery of this alert.
        return self._deliveries.for_alert(alert_id)
