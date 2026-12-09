-- FILE PURPOSE: creates the first version of every table. Run once, by db/migrations.py, on a new database.
-- Each comment line starts with two dashes. The runner (db/migrations.py) removes such lines before it splits
-- the file into statements at semicolons, so the comments never reach the database and cost nothing.
--
-- AeroGuard schema v1. Ids are application-generated text; timestamps are ISO-8601 text.
--
-- WHAT THIS FILE DOES
--   Creates the first set of tables. db/migrations.py runs it once on a new database (and never again).
--   0002_batch_ingestion.sql later adds columns and tables; read both files to see the full current schema.
--
-- HOW TO READ SQL TABLE DEFINITIONS
--   CREATE TABLE name ( column TYPE rules, ... )   defines a table (like a spreadsheet with fixed columns).
--   TEXT / INTEGER / DOUBLE PRECISION              text, whole number, decimal number.
--   PRIMARY KEY                                    the column(s) that uniquely identify a row.
--   NOT NULL                                       a value is required.
--   UNIQUE                                         no two rows may share this value.
--   DEFAULT x                                      value used when none is given.
--   CHECK (...)                                    the database refuses values outside the allowed list.
--   REFERENCES other(id)                           "foreign key": the value must be an existing row of the other
--                                                  table. This is how tables are linked.
--   CREATE INDEX                                   a lookup structure that makes searches on those columns fast.
--
-- NOTE: comments must sit on their own lines starting with two dashes; a dash-comment at the end of a SQL line
-- would not be removed by the runner.

-- People who can sign in. password_hash holds a salted hash, never the password itself (security/passwords.py).
-- failed_attempts and locked_until were removed again in 0002 (sign-in throttling moved to login_throttle).
-- CREATE TABLE users: start a new table named users.
CREATE TABLE users (
    -- id: the unique identifier of the user, text, must be present and unique (PRIMARY KEY).
    id TEXT PRIMARY KEY,
    -- name: the person's full name, text, required.
    name TEXT NOT NULL,
    -- username: the sign-in name, text, required, and no two users may have the same one (UNIQUE).
    username TEXT NOT NULL UNIQUE,
    -- email: optional text, may be empty (no NOT NULL).
    email TEXT,
    -- password_hash: the stored salted hash of the password, text, required.
    password_hash TEXT NOT NULL,
    -- role: text, required; CHECK allows only these three values.
    role TEXT NOT NULL CHECK (role IN ('engineer','supervisor','admin')),
    -- status: text, required; only Active or Disabled are allowed.
    status TEXT NOT NULL CHECK (status IN ('Active','Disabled')),
    -- failed_attempts: a counter (whole number), starts at 0; removed later in 0002.
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    -- locked_until: optional time until which the account is locked; removed later in 0002.
    locked_until TEXT,
    -- last_access_at: optional time of the last successful sign-in.
    last_access_at TEXT,
    -- created_at: when the account was created, required.
    created_at TEXT NOT NULL,
    -- updated_at: when the account was last changed, required.
    updated_at TEXT NOT NULL,
    -- created_by: optional id of the administrator who created the account (empty for the first admin).
    created_by TEXT
-- Close the users table definition.
);

-- One row per aircraft engine. id = subset + "_" + unit, e.g. "FD001_7" (domain/engines.py builds it).
-- CREATE TABLE engines: start the table of engines.
CREATE TABLE engines (
    -- id: the engine identifier such as FD001_7, unique, text.
    id TEXT PRIMARY KEY,
    -- subset: the fleet group the engine belongs to, e.g. FD001, text, required.
    subset TEXT NOT NULL,
    -- unit: the engine number inside its subset, whole number, required.
    unit INTEGER NOT NULL,
    -- engine_type: a description such as "Turbofan Engine", required.
    engine_type TEXT NOT NULL,
    -- operating_conditions: how many operating conditions the subset has (1 or 6), whole number.
    operating_conditions INTEGER NOT NULL,
    -- created_at: when AeroGuard first registered the engine.
    created_at TEXT NOT NULL,
    -- The pair (subset, unit) must be unique, so an engine cannot be registered twice.
    UNIQUE (subset, unit)
-- Close the engines table definition.
);

-- The raw observations exactly as uploaded: one row per engine per operating cycle (flight).
-- The primary key (engine_id, cycle) guarantees an engine never has two different rows for the same cycle.
-- CREATE TABLE sensor_readings: start the table of raw measurements.
CREATE TABLE sensor_readings (
    -- engine_id: which engine this reading belongs to; REFERENCES engines(id) means it must exist there.
    engine_id TEXT NOT NULL REFERENCES engines(id),
    -- cycle: the flight number of the reading, whole number.
    cycle INTEGER NOT NULL,
    -- setting_1..3: the three operating settings, i.e. the flight condition of the cycle (inputs to the engine, not
    -- sensor readings). Files name them altitude, Mach and TRA; app/domain/sensors.py explains every column.
    -- setting_1 = altitude, in thousands of feet (0 = sea level, 42 = 42,000 ft).
    setting_1 DOUBLE PRECISION NOT NULL,
    -- setting_2 = flight Mach number: true airspeed divided by the local speed of sound (0 to 0.84 in the NASA data).
    setting_2 DOUBLE PRECISION NOT NULL,
    -- Databases differ on whether -0.0 keeps its sign; the RUL model's flight-condition key depends on it.
    -- setting_2_negative_zero: 1 when setting_2 was stored as negative zero, otherwise 0.
    setting_2_negative_zero INTEGER NOT NULL DEFAULT 0,
    -- setting_3 = throttle resolver angle (TRA): the pilot's thrust-lever demand (100 or 60 in the NASA data).
    setting_3 DOUBLE PRECISION NOT NULL,
    -- sensor_1..21: the 21 sensor readings, the engine's response, in NASA's column order. Files name them by their
    -- engineering symbols (T2 ... W32). Every value is a required decimal number.
    -- sensor_1 = T2: total temperature at the fan inlet, deg R (set by the flight condition).
    sensor_1 DOUBLE PRECISION NOT NULL,
    -- sensor_2 = T24: total temperature at the LPC (low-pressure compressor) outlet, deg R.
    sensor_2 DOUBLE PRECISION NOT NULL,
    -- sensor_3 = T30: total temperature at the HPC (high-pressure compressor) outlet, deg R.
    sensor_3 DOUBLE PRECISION NOT NULL,
    -- sensor_4 = T50: total temperature at the LPT (low-pressure turbine) outlet, deg R.
    sensor_4 DOUBLE PRECISION NOT NULL,
    -- sensor_5 = P2: pressure at the fan inlet, psia (set by the flight condition).
    sensor_5 DOUBLE PRECISION NOT NULL,
    -- sensor_6 = P15: total pressure in the bypass duct, psia.
    sensor_6 DOUBLE PRECISION NOT NULL,
    -- sensor_7 = P30: total pressure at the HPC outlet, psia.
    sensor_7 DOUBLE PRECISION NOT NULL,
    -- sensor_8 = Nf: physical fan speed, rpm.
    sensor_8 DOUBLE PRECISION NOT NULL,
    -- sensor_9 = Nc: physical core speed, rpm.
    sensor_9 DOUBLE PRECISION NOT NULL,
    -- sensor_10 = epr: engine pressure ratio, no unit.
    sensor_10 DOUBLE PRECISION NOT NULL,
    -- sensor_11 = Ps30: static pressure at the HPC outlet, psia.
    sensor_11 DOUBLE PRECISION NOT NULL,
    -- sensor_12 = phi: ratio of fuel flow to Ps30, pounds of fuel per second per psi.
    sensor_12 DOUBLE PRECISION NOT NULL,
    -- sensor_13 = NRf: corrected fan speed, rpm.
    sensor_13 DOUBLE PRECISION NOT NULL,
    -- sensor_14 = NRc: corrected core speed, rpm.
    sensor_14 DOUBLE PRECISION NOT NULL,
    -- sensor_15 = BPR: bypass ratio, no unit.
    sensor_15 DOUBLE PRECISION NOT NULL,
    -- sensor_16 = farB: burner fuel-air ratio, no unit.
    sensor_16 DOUBLE PRECISION NOT NULL,
    -- sensor_17 = htBleed: bleed enthalpy, no unit given by NASA.
    sensor_17 DOUBLE PRECISION NOT NULL,
    -- sensor_18 = Nf_dmd: demanded fan speed, rpm.
    sensor_18 DOUBLE PRECISION NOT NULL,
    -- sensor_19 = PCNfR_dmd: demanded corrected fan speed, percent.
    sensor_19 DOUBLE PRECISION NOT NULL,
    -- sensor_20 = W31: HPT (high-pressure turbine) coolant bleed, lbm/s.
    sensor_20 DOUBLE PRECISION NOT NULL,
    -- sensor_21 = W32: LPT coolant bleed, lbm/s.
    sensor_21 DOUBLE PRECISION NOT NULL,
    -- The pair (engine_id, cycle) is the primary key: one reading per engine per cycle, ever.
    PRIMARY KEY (engine_id, cycle)
-- Close the sensor_readings table definition.
);

-- One saved assessment of an engine: the AI results (rul, anomaly), the rule-layer results (health_score, risk,
-- action), the explanation text and the top sensors (factors_json, a JSON list stored as text).
-- trigger says why it ran (batch, fleet run or manual re-run). Old assessments are kept as history.
-- CREATE TABLE analyses: start the table of saved assessments.
CREATE TABLE analyses (
    -- id: unique id of this assessment.
    id TEXT PRIMARY KEY,
    -- engine_id: the engine that was assessed; must exist in engines.
    engine_id TEXT NOT NULL REFERENCES engines(id),
    -- created_at: when the assessment was saved.
    created_at TEXT NOT NULL,
    -- trigger: why it ran, e.g. "Batch Analysis".
    trigger TEXT NOT NULL,
    -- requested_by: id of the user who asked, empty for automatic runs.
    requested_by TEXT,
    -- requested_by_name: that user's name, kept so the history still shows it if the account changes.
    requested_by_name TEXT,
    -- cycle: the latest cycle the assessment is about.
    cycle INTEGER NOT NULL,
    -- rul: predicted remaining useful life in flight cycles, decimal.
    rul DOUBLE PRECISION NOT NULL,
    -- health_score: 0 to 100, decimal.
    health_score DOUBLE PRECISION NOT NULL,
    -- risk: the risk level; CHECK limits it to the four allowed words.
    risk TEXT NOT NULL CHECK (risk IN ('Low','Medium','High','Critical')),
    -- anomaly_flag: 1 when unusual behaviour was detected, otherwise 0.
    anomaly_flag INTEGER NOT NULL,
    -- anomaly_score: the raw score from the Isolation Forest, decimal.
    anomaly_score DOUBLE PRECISION NOT NULL,
    -- action_label, timeframe, recommendation: the fixed maintenance action text shown to people.
    action_label TEXT NOT NULL,
    -- timeframe: how soon to act, for example "within the next 5 to 10 flight cycles".
    timeframe TEXT NOT NULL,
    -- recommendation: the full recommendation paragraph shown to people.
    recommendation TEXT NOT NULL,
    -- summary: the explanation paragraph.
    summary TEXT NOT NULL,
    -- factors_json: the list of top sensors, stored as JSON text.
    factors_json TEXT NOT NULL,
    -- explanation_source: who wrote the wording, "template" or "groq".
    explanation_source TEXT NOT NULL,
    -- model_version: the name of the model combination that produced the numbers.
    model_version TEXT NOT NULL
-- Close the analyses table definition.
);
-- An index speeds up "all assessments of this engine, in time order". It stores a sorted lookup table.
CREATE INDEX idx_analyses_engine_time ON analyses (engine_id, created_at);

-- Fleet-wide re-analysis runs and their progress (total / completed; failed is added in 0002).
-- CREATE TABLE analysis_jobs: start the table that records each fleet run.
CREATE TABLE analysis_jobs (
    -- id: unique id of the run.
    id TEXT PRIMARY KEY,
    -- status: running, completed or failed; CHECK allows only these.
    status TEXT NOT NULL CHECK (status IN ('running','completed','failed')),
    -- requested_by, requested_by_name: who started the run.
    requested_by TEXT,
    -- requested_by_name: the requester's name, kept with the row.
    requested_by_name TEXT,
    -- started_at, finished_at: when the run began, and ended (finished_at stays empty while it runs).
    started_at TEXT NOT NULL,
    -- finished_at: when the run ended; empty while it is still running.
    finished_at TEXT,
    -- total: how many engines the run covers; completed: how many are done. DEFAULT 0 = starts at zero.
    total INTEGER NOT NULL DEFAULT 0,
    -- completed: how many engines have finished so far.
    completed INTEGER NOT NULL DEFAULT 0,
    -- error: a readable reason when the run failed.
    error TEXT
-- Close the analysis_jobs table definition.
);

-- Maintenance actions logged by engineers on an engine.
-- CREATE TABLE maintenance_records: start the maintenance log table.
CREATE TABLE maintenance_records (
    -- id: unique id of the record.
    id TEXT PRIMARY KEY,
    -- engine_id: the engine that was worked on.
    engine_id TEXT NOT NULL REFERENCES engines(id),
    -- performed_on: the calendar date of the work (YYYY-MM-DD).
    performed_on TEXT NOT NULL,
    -- action: one of the fixed maintenance action names.
    action TEXT NOT NULL,
    -- notes: free text; empty by default instead of NULL.
    notes TEXT NOT NULL DEFAULT '',
    -- performed_by_id, performed_by_name: the engineer who logged it.
    performed_by_id TEXT NOT NULL,
    -- performed_by_name: the engineer's name, kept so the history still shows it.
    performed_by_name TEXT NOT NULL,
    -- created_at: when the record was saved (can differ from performed_on).
    created_at TEXT NOT NULL
-- Close the maintenance_records table definition.
);
-- Speeds up "all maintenance records of this engine, by date".
CREATE INDEX idx_maintenance_engine ON maintenance_records (engine_id, performed_on);

-- Administrator-editable conditions that raise alerts (e.g. Health Score below 35).
-- recipient_roles is a JSON list of roles that receive the alert.
-- CREATE TABLE alert_rules: start the table of alert rules.
CREATE TABLE alert_rules (
    -- id: unique id of the rule.
    id TEXT PRIMARY KEY,
    -- name: a readable name, e.g. "Health Score below 35".
    name TEXT NOT NULL,
    -- rule_type: which kind of condition; CHECK allows only these four.
    rule_type TEXT NOT NULL CHECK (rule_type IN ('health_below','rul_below','risk_at_least','anomaly_detected')),
    -- threshold: the number used by the health and RUL rules; empty for the others.
    threshold DOUBLE PRECISION,
    -- min_risk: the lowest risk level for a risk rule; empty for the others.
    min_risk TEXT,
    -- severity: how serious the alerts from this rule are.
    severity TEXT NOT NULL CHECK (severity IN ('Low','Medium','High','Critical')),
    -- recipient_roles: JSON text such as ["engineer","supervisor"].
    recipient_roles TEXT NOT NULL,
    -- enabled: 1 = the rule is active, 0 = switched off. DEFAULT 1 = active from the start.
    enabled INTEGER NOT NULL DEFAULT 1,
    -- created_at, updated_at, updated_by: when it was made, last changed, and by whom.
    created_at TEXT NOT NULL,
    -- updated_at: when the rule was last changed.
    updated_at TEXT NOT NULL,
    -- updated_by: the administrator who last changed the rule (empty for the default rules).
    updated_by TEXT
-- Close the alert_rules table definition.
);

-- Raised alerts. kind 'engine' = a rule fired for an engine; kind 'system' = a summary or failure notice
-- (e.g. "Batch B-014 completed..."). An alert stays 'open' until someone acknowledges it.
-- CREATE TABLE alerts: start the table of raised alerts.
CREATE TABLE alerts (
    -- id: unique id of the alert.
    id TEXT PRIMARY KEY,
    -- rule_id: the rule that fired it (empty for system notices).
    rule_id TEXT REFERENCES alert_rules(id),
    -- engine_id: the engine concerned (empty for system notices).
    engine_id TEXT REFERENCES engines(id),
    -- analysis_id: the assessment that triggered it.
    analysis_id TEXT REFERENCES analyses(id),
    -- kind: 'engine' or 'system'.
    kind TEXT NOT NULL CHECK (kind IN ('engine','system')),
    -- severity: Low, Medium, High or Critical.
    severity TEXT NOT NULL CHECK (severity IN ('Low','Medium','High','Critical')),
    -- message: the text people read.
    message TEXT NOT NULL,
    -- status: open until acknowledged, then acknowledged.
    status TEXT NOT NULL CHECK (status IN ('open','acknowledged')),
    -- created_at: when raised.
    created_at TEXT NOT NULL,
    -- acknowledged_by, acknowledged_by_name, acknowledged_at: who acknowledged it and when (empty while open).
    acknowledged_by TEXT,
    -- acknowledged_by_name: the name of the person who acknowledged it, kept with the row.
    acknowledged_by_name TEXT,
    -- acknowledged_at: when it was acknowledged; empty while still open.
    acknowledged_at TEXT
-- Close the alerts table definition.
);
-- Speeds up "is there an open alert for this rule and engine?", which is checked on every analysis.
CREATE INDEX idx_alerts_open ON alerts (rule_id, engine_id, status);

-- Who received which alert, through which channel, and whether it worked. The in-app rows are the users'
-- notification inboxes (read_at = when they opened it).
-- CREATE TABLE alert_deliveries: start the table of who got which alert.
CREATE TABLE alert_deliveries (
    -- id: unique id of this delivery.
    id TEXT PRIMARY KEY,
    -- alert_id: which alert was delivered.
    alert_id TEXT NOT NULL REFERENCES alerts(id),
    -- recipient_id: which user received it.
    recipient_id TEXT NOT NULL REFERENCES users(id),
    -- channel: 'in_app' (notification inbox) or 'email'.
    channel TEXT NOT NULL CHECK (channel IN ('in_app','email')),
    -- status: delivered, failed or skipped.
    status TEXT NOT NULL CHECK (status IN ('delivered','failed','skipped')),
    -- detail: the reason when it failed or was skipped.
    detail TEXT,
    -- delivered_at: when the delivery was recorded.
    delivered_at TEXT NOT NULL,
    -- read_at: when the user opened the notification; empty = unread.
    read_at TEXT,
    -- The same alert must not be delivered to the same person through the same channel twice.
    UNIQUE (alert_id, recipient_id, channel)
-- Close the alert_deliveries table definition.
);
-- Speeds up "this user's inbox, newest first".
CREATE INDEX idx_deliveries_recipient ON alert_deliveries (recipient_id, channel, delivered_at);

-- A log of generated PDF reports (the PDF itself is rebuilt on request, not stored).
-- CREATE TABLE reports: start the table of generated reports.
CREATE TABLE reports (
    -- id: unique id of the report record.
    id TEXT PRIMARY KEY,
    -- engine_id and analysis_id: which engine and which assessment the report describes.
    engine_id TEXT NOT NULL REFERENCES engines(id),
    -- analysis_id: the assessment the report describes, which must exist.
    analysis_id TEXT NOT NULL REFERENCES analyses(id),
    -- generated_by, generated_by_name, generated_at: who created it and when.
    generated_by TEXT NOT NULL,
    -- generated_by_name: the name of the person who generated the report.
    generated_by_name TEXT NOT NULL,
    -- generated_at: when the report was generated.
    generated_at TEXT NOT NULL,
    -- filename: the suggested download name; size_bytes: the size of the PDF.
    filename TEXT NOT NULL,
    -- size_bytes: the size of the generated PDF in bytes.
    size_bytes INTEGER NOT NULL
-- Close the reports table definition.
);

-- Audit trail: who did what and when (sign-ins, account changes, uploads, analyses...). Written by
-- repositories/audit.py; detail_json holds extra facts as JSON text.
-- CREATE TABLE audit_events: start the audit trail table.
CREATE TABLE audit_events (
    -- id: unique id of the event.
    id TEXT PRIMARY KEY,
    -- occurred_at: when it happened.
    occurred_at TEXT NOT NULL,
    -- actor_id, actor_name: who did it (empty for automatic actions).
    actor_id TEXT,
    -- actor_name: the name of the person who did it, kept with the row.
    actor_name TEXT,
    -- action: a short name such as "user.created".
    action TEXT NOT NULL,
    -- target_type, target_id: what was acted on (e.g. type "user" and that user's id).
    target_type TEXT,
    -- target_id: the identifier of what was acted on.
    target_id TEXT,
    -- detail_json: extra facts, stored as JSON text.
    detail_json TEXT NOT NULL
-- Close the audit_events table definition.
);
-- Speeds up "events in time order".
CREATE INDEX idx_audit_time ON audit_events (occurred_at);
