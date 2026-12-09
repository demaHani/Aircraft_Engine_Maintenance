-- FILE PURPOSE: the second schema version. It adds the batch tables, links existing tables to batches,
-- and replaces the per-user lockout columns. Runs once, after 0001_initial.sql, on every installation.
-- Comment lines start with two dashes; db/migrations.py removes them before splitting the file at semicolons.
--
-- AeroGuard schema v2: sensor-data batches, batch traceability and safer sign-in.
-- Existing rows are kept. Observations and analyses created before batch tracking keep batch_id = NULL:
-- AeroGuard does not invent which upload supplied them or when it was received.
--
-- WHAT THIS FILE DOES
--   * adds data_batches (one row per uploaded CSV) and batch_engine_results (what happened to each engine);
--   * links observations, analyses and alerts to the batch they came from (batch_id columns);
--   * lets the database itself prevent duplicate open alerts (a unique index);
--   * replaces per-user lockout columns with login_throttle (per username AND device) and adds revoked_tokens.
--
-- NEW SQL WORDS
--   ALTER TABLE t ADD COLUMN ...   add a column to an existing table (existing rows get NULL or the DEFAULT).
--   ALTER TABLE t DROP COLUMN ...  remove a column.
--   CREATE UNIQUE INDEX ... WHERE  a "partial" unique index: uniqueness applies only to rows matching WHERE.
--   EXISTS (SELECT ...)            true when the inner query finds at least one row.

-- One row per uploaded file, including files that fail validation. Timestamps are UTC ISO-8601 text.
-- seq is the visible number (B-001 has seq 1). file_hash (SHA-256 of the bytes) detects re-uploads of the same file.
-- status follows the lifecycle in domain/batches.py. issues_json lists validation problems shown to the user.
-- CREATE TABLE data_batches: start the table of uploaded files.
CREATE TABLE data_batches (
    -- id: unique id of the batch (text such as "B-001").
    id TEXT PRIMARY KEY,
    -- seq: the batch number as a whole number; UNIQUE so no two batches share a number.
    seq INTEGER NOT NULL UNIQUE,
    -- original_filename: the file name as uploaded.
    original_filename TEXT NOT NULL,
    -- file_hash: fingerprint of the file's bytes, used to spot the same file uploaded twice.
    file_hash TEXT NOT NULL,
    -- file_size: size of the file in bytes.
    file_size INTEGER NOT NULL,
    -- uploaded_by: the user who uploaded it; must exist in users.
    uploaded_by TEXT NOT NULL REFERENCES users(id),
    -- uploaded_by_name: the uploader's name, kept for the history.
    uploaded_by_name TEXT NOT NULL,
    -- status: where the batch is in its lifecycle; CHECK allows only these eight words.
    status TEXT NOT NULL CHECK (status IN ('uploaded','validating','validation_failed','importing','analyzing',
                                           -- The last allowed status words, the rest of the CHECK list.
                                           'completed','partially_analyzed','failed')),
    -- received_at: when the upload arrived.
    received_at TEXT NOT NULL,
    -- processing_started_at, imported_at, completed_at: milestones; empty until that step is reached.
    processing_started_at TEXT,
    -- imported_at: when the rows were saved; empty until the import happens.
    imported_at TEXT,
    -- completed_at: when the whole batch finished; empty until then.
    completed_at TEXT,
    -- total_rows .. insufficient_engines: counters. DEFAULT 0 = start at zero; they are filled in as work progresses.
    total_rows INTEGER NOT NULL DEFAULT 0,
    -- valid_rows: rows that passed every check.
    valid_rows INTEGER NOT NULL DEFAULT 0,
    -- imported_rows: rows saved as new observations.
    imported_rows INTEGER NOT NULL DEFAULT 0,
    -- duplicate_rows: rows skipped because they were already stored.
    duplicate_rows INTEGER NOT NULL DEFAULT 0,
    -- total_engines: how many engines the file contains.
    total_engines INTEGER NOT NULL DEFAULT 0,
    -- new_engines: engines the batch registered for the first time.
    new_engines INTEGER NOT NULL DEFAULT 0,
    -- updated_engines: engines that already existed and received new data.
    updated_engines INTEGER NOT NULL DEFAULT 0,
    -- analyzed_engines: engines whose analysis succeeded.
    analyzed_engines INTEGER NOT NULL DEFAULT 0,
    -- failed_engines: engines whose analysis failed.
    failed_engines INTEGER NOT NULL DEFAULT 0,
    -- insufficient_engines: engines with too few cycles to assess.
    insufficient_engines INTEGER NOT NULL DEFAULT 0,
    -- ignored_columns_json: extra CSV columns that were skipped, as JSON text; '[]' means an empty list.
    ignored_columns_json TEXT NOT NULL DEFAULT '[]',
    -- issues_json: the validation problems, as JSON text.
    issues_json TEXT NOT NULL DEFAULT '[]',
    -- error_summary: a readable message when the batch failed.
    error_summary TEXT,
    -- duplicate_of: the earlier batch this one repeats, if any; it links to another row of this same table.
    duplicate_of TEXT REFERENCES data_batches(id)
-- Close the data_batches table definition.
);
-- Speeds up "is this file already imported?" by its fingerprint.
CREATE INDEX idx_batches_hash ON data_batches (file_hash);
-- Speeds up "batches in status X" lookups (e.g. the ones still running).
CREATE INDEX idx_batches_status ON data_batches (status);

-- What happened to each engine of a batch.
-- status: pending (waiting) -> analyzed | failed | insufficient_data (fewer than 5 cycles) | no_new_data.
-- CREATE TABLE batch_engine_results: start the per-engine outcome table.
CREATE TABLE batch_engine_results (
    -- batch_id: which batch this row belongs to.
    batch_id TEXT NOT NULL REFERENCES data_batches(id),
    -- engine_id: which engine.
    engine_id TEXT NOT NULL REFERENCES engines(id),
    -- is_new_engine: 1 when the batch registered this engine for the first time, otherwise 0.
    is_new_engine INTEGER NOT NULL,
    -- new_readings_count / duplicate_readings_count: how many rows were new, and how many were already stored.
    new_readings_count INTEGER NOT NULL,
    -- duplicate_readings_count: how many rows of this engine were already stored.
    duplicate_readings_count INTEGER NOT NULL,
    -- first_cycle, last_cycle: the range of new cycles (empty when there were none).
    first_cycle INTEGER,
    -- last_cycle: the last new cycle; empty when there were none.
    last_cycle INTEGER,
    -- status: the outcome, one of the five allowed words.
    status TEXT NOT NULL CHECK (status IN ('pending','analyzed','failed','insufficient_data','no_new_data')),
    -- analysis_id: the assessment produced, if any.
    analysis_id TEXT REFERENCES analyses(id),
    -- error_message, started_at, completed_at: details of the attempt.
    error_message TEXT,
    -- started_at: when this engine's analysis started.
    started_at TEXT,
    -- completed_at: when this engine's analysis finished.
    completed_at TEXT,
    -- One row per (batch, engine) pair.
    PRIMARY KEY (batch_id, engine_id)
-- Close the batch_engine_results table definition.
);
-- Speeds up "batches that touched this engine".
CREATE INDEX idx_batch_results_engine ON batch_engine_results (engine_id, new_readings_count);

-- Traceability: the batch that supplied each observation, the newest batch an analysis includes,
-- and the batch a summary notification belongs to.
-- ALTER TABLE ... ADD COLUMN adds one new column to an existing table. Old rows get NULL (no batch known).
ALTER TABLE sensor_readings ADD COLUMN batch_id TEXT REFERENCES data_batches(id);
-- analyses.batch_id: the newest batch this assessment includes; empty for older rows.
ALTER TABLE analyses ADD COLUMN batch_id TEXT REFERENCES data_batches(id);
-- alerts.batch_id: the batch a summary notification belongs to; empty for older rows.
ALTER TABLE alerts ADD COLUMN batch_id TEXT REFERENCES data_batches(id);

-- Fleet runs record per-engine failures instead of stopping at the first one.
-- The new column counts failed engines in a fleet run; DEFAULT 0 gives existing runs the value zero.
ALTER TABLE analysis_jobs ADD COLUMN failed INTEGER NOT NULL DEFAULT 0;

-- At most one open alert per rule and engine, enforced by the database rather than by a read-then-insert check.
-- Any duplicates left by an earlier race are closed first, because the unique index cannot be created while they exist.
-- UPDATE changes existing rows. Here: close every open alert that has an older open twin for the same rule and engine.
UPDATE alerts SET status = 'acknowledged', acknowledged_by_name = 'System (duplicate alert)',
       -- The acknowledgement time of a duplicate is set to its creation time.
       acknowledged_at = created_at
 -- WHERE selects which rows are changed: open alerts that have an older open twin (checked by EXISTS below).
 WHERE status = 'open' AND rule_id IS NOT NULL AND EXISTS (
       -- The inner query looks for an older open alert with the same rule and engine.
       SELECT 1 FROM alerts older
        -- Keep only the open alerts that have an older open twin for the same rule and engine.
        WHERE older.rule_id = alerts.rule_id AND older.engine_id = alerts.engine_id AND older.status = 'open'
          -- "older" means created earlier, or created at the same moment with a smaller id (a tie-breaker).
          AND (older.created_at < alerts.created_at OR (older.created_at = alerts.created_at AND older.id < alerts.id)));
-- CREATE UNIQUE INDEX with WHERE: uniqueness applies only to open alerts, so acknowledged ones may repeat.
CREATE UNIQUE INDEX uq_alerts_one_open ON alerts (rule_id, engine_id) WHERE status = 'open';

-- Failed sign-ins are counted per (username, client), so a wrong password from one place cannot lock the
-- account everywhere, and unknown usernames behave exactly like real ones.
-- CREATE TABLE login_throttle: start the table of failed-sign-in counters.
CREATE TABLE login_throttle (
    -- username_key: the lower-case username.
    username_key TEXT NOT NULL,
    -- client: the device address the attempts came from.
    client TEXT NOT NULL,
    -- failures: how many wrong passwords so far.
    failures INTEGER NOT NULL,
    -- locked_until: when the pause ends; empty when there is no pause.
    locked_until TEXT,
    -- updated_at: when the counter last changed.
    updated_at TEXT NOT NULL,
    -- One counter per (username, client) pair.
    PRIMARY KEY (username_key, client)
-- Close the login_throttle table definition.
);
-- DROP COLUMN removes the old per-user lockout columns, because throttling now lives in login_throttle.
ALTER TABLE users DROP COLUMN failed_attempts;
-- Remove the per-user lockout column locked_until from users.
ALTER TABLE users DROP COLUMN locked_until;

-- Tokens revoked by signing out, kept until they would have expired anyway.
-- jti is the token's unique ID (security/tokens.py puts one in every token).
-- CREATE TABLE revoked_tokens: start the table of signed-out tokens.
CREATE TABLE revoked_tokens (
    -- jti: the token's unique id; the primary key makes each token listed once.
    jti TEXT PRIMARY KEY,
    -- expires_at: when the token would have expired; after that the row is no longer needed.
    expires_at TEXT NOT NULL
-- Close the revoked_tokens table definition.
);
