// Shared types: the shape of every object the backend's JSON carries, mirrored from backend/app/api/serializers.py.
// Types exist only while the code is written and built; they add nothing to the running app.

// The risk levels, from lowest to highest. Only these four strings are valid.
export type RiskLevel = 'Low' | 'Medium' | 'High' | 'Critical';
// The three roles that can sign in. Only these strings are valid.
export type Role = 'engineer' | 'supervisor' | 'admin';
// The pages of the app. These string values are also route keys inside App, so navigation can only use a declared view.
export type AppView =
  // Engineer pages.
  | 'engineer-fleet'
  // Opens one engine's details for an engineer.
  | 'engineer-engine'
  // Opens the notifications list for an engineer.
  | 'engineer-notifications'
  // Opens the reports page for an engineer.
  | 'engineer-reports'
  // Supervisor pages.
  | 'supervisor-overview'
  // Opens one engine's details for a supervisor.
  | 'supervisor-engine'
  // Opens the batches page for a supervisor.
  | 'supervisor-batches'
  // Opens the maintenance activity page for a supervisor.
  | 'supervisor-activity'
  // Opens the reports page for a supervisor.
  | 'supervisor-reports'
  // Opens the notifications list for a supervisor.
  | 'supervisor-notifications'
  // Administrator pages.
  | 'admin-overview'
  // Opens the accounts page for an administrator.
  | 'admin-actors'
  // Opens the alert rules and the alert log for an administrator.
  | 'admin-rules'
  // Opens the fleet page for an administrator.
  | 'admin-fleet'
  // Opens one engine's details for an administrator.
  | 'admin-engine'
  // Opens the batches page for an administrator.
  | 'admin-batches'
  // Opens the reports page for an administrator.
  | 'admin-reports'
  // Opens the notifications list for an administrator.
  | 'admin-notifications';

// A user account as the backend returns it.
export interface User {
  // Unique account identifier.
  id: string;
  // Full name shown on screen.
  name: string;
  // The sign-in name.
  username: string;
  // The e-mail address, or null when none was given.
  email: string | null;
  // The role that decides which pages the account may open.
  role: Role;
  // Whether the account can sign in.
  status: 'Active' | 'Disabled';
  // When the account last signed in, or null if never.
  lastAccess: string | null;
  // When the account was created.
  createdAt: string;
}

// One sensor's contribution to an assessment, ranked by how much it moved the prediction.
export interface AnalysisFactor {
  // Position in the ranking; 1 is the strongest factor.
  rank: number;
  // The sensor key, e.g. "sensor_3".
  sensor: string;
  // The short symbol of the sensor, e.g. "T30".
  symbol: string;
  // The full sensor name.
  name: string;
  // The unit of the sensor reading.
  unit: string;
  // Whether the reading went up, down, or stayed flat.
  direction: 'up' | 'down' | 'flat';
  // A short human label for the factor.
  label: string;
  // A short description of how the reading changed.
  change: string;
  rulImpact: number; // flight cycles added to (+) or removed from (-) the predicted RUL, from SHAP
  // The effect of this factor in words (e.g. shortens life).
  effect: string;
  // The likely physical driver of the change.
  driver: string;
  // A longer plain-language explanation of the factor.
  explanation: string;
}

// One saved assessment of an engine.
export interface Analysis {
  // Unique assessment identifier.
  id: string;
  // The engine the assessment belongs to.
  engineId: string;
  timestamp: string; // when AeroGuard saved the assessment
  // What started the assessment.
  trigger: 'Manual Analysis' | 'Fleet Analysis' | 'Batch Analysis';
  // The flight cycle the engine was at when assessed.
  cycle: number;
  rul: number; // Remaining Useful Life in flight cycles
  // The health score of the engine.
  healthScore: number;
  // The risk level the Health Score alone points to under the backend's rules (below 30 Critical, below 60 High,
  // below 80 Medium, otherwise Low); every Health Score is painted in this level's colour.
  healthBand: RiskLevel;
  // The risk level the rule layer derived from the RUL, the Health Score and the anomaly flag.
  risk: RiskLevel;
  // Whether the anomaly detector flagged the recent readings.
  anomalyFlag: boolean;
  // The short action label shown on cards.
  actionLabel: string;
  // Optional time window for the action (e.g. "within the next 5 to 10 flight cycles").
  timeframe?: string;
  // The recommendation in full.
  recommendation: string;
  // The plain-language summary shown to people.
  summary: string;
  // Whether the wording came from the language model or the built-in template.
  explanationSource: 'groq' | 'template';
  batchId: string | null; // newest data batch the assessment includes (null: data from before batch tracking)
  // The sensors that most influenced the assessment; may be absent in older records.
  factors?: AnalysisFactor[];
  // The version of the prediction model used.
  modelVersion?: string;
  // Who asked for the assessment, when recorded.
  requestedBy?: string | null;
}

/** When AeroGuard received an engine's newest data (not when the sensors measured it). */
export interface DataReceipt {
  // The batch that delivered the newest data.
  batchId: string;
  // When AeroGuard received that batch.
  receivedAt: string;
}

/** 'outdated': newer data arrived than the latest successful assessment includes. */
// Whether an engine has an assessment, one that is up to date, or one that is behind the newest data.
export type AssessmentState = 'none' | 'current' | 'outdated';

// One engine in the fleet.
export interface Engine {
  // The engine identifier, e.g. "FD001_1".
  id: string;
  // The engine number within its dataset.
  engineNumber: number;
  // The source dataset name, e.g. "FD001".
  dataset: string;
  // The engine type description.
  type: string;
  // How many flight conditions (altitude, Mach number and TRA combinations) the engine's subset flies in:
  // 1 for FD001 and FD003 (sea level), 6 for FD002 and FD004.
  operatingConditions: number;
  // The latest flight cycle recorded, or null if none.
  currentCycle: number | null;
  latestData: DataReceipt | null; // null for data recorded before batch tracking
  analysis: Analysis | null; // the latest successful assessment, null until there is one
  // Whether the assessment is missing, current, or outdated.
  assessment: AssessmentState;
}

// One maintenance activity recorded for an engine.
export interface MaintenanceRecord {
  // Unique record identifier.
  id: string;
  // The engine the activity was done on.
  engineId: string;
  // The date the work was done.
  date: string;
  // The action taken, chosen from the maintenance list.
  action: string;
  // Who recorded the work.
  performedBy: string;
  // Free-text notes.
  notes: string;
  // When the record was saved.
  recordedAt: string;
}

// One in-app notification for a person.
export interface Notification {
  id: string; // delivery id: read state belongs to the recipient
  // The alert this notification comes from.
  alertId: string;
  // How serious the event is.
  severity: RiskLevel;
  // The engine involved, or null for system events.
  engineId: string | null;
  batchId: string | null; // set on batch summaries
  // The message text.
  event: string;
  // Whether the event concerns an engine or the whole system.
  kind: 'engine' | 'system';
  // When the event happened.
  timestamp: string;
  // Whether this person has read it.
  read: boolean;
  // Whether the alert is still open or has been acknowledged.
  status: 'open' | 'acknowledged';
  // Who acknowledged the alert, or null.
  acknowledgedBy: string | null;
  // When it was acknowledged, or null.
  acknowledgedAt: string | null;
}

// A rule that decides when an alert is raised.
export interface AlertRule {
  // Unique rule identifier.
  id: string;
  // The rule's display name.
  name: string;
  // The kind of condition the rule checks.
  ruleType: 'health_below' | 'rul_below' | 'risk_at_least' | 'anomaly_detected';
  // The numeric limit, when the rule type needs one.
  threshold: number | null;
  // The minimum risk level, when the rule type needs one.
  minRisk: RiskLevel | null;
  // The severity given to alerts this rule raises.
  severity: RiskLevel;
  // The roles that receive the alerts.
  recipientRoles: Role[];
  // Whether the rule is active.
  enabled: boolean;
  // When the rule was last changed.
  updatedAt: string;
}

// One entry in the alert log.
export interface AlertLogEntry {
  // Unique alert identifier.
  id: string;
  // Whether the alert concerns an engine or the whole system.
  kind: 'engine' | 'system';
  // How serious the alert is.
  severity: RiskLevel;
  // The engine involved, or null.
  engineId: string | null;
  // The batch involved, or null.
  batchId: string | null;
  // The alert message.
  message: string;
  // Whether the alert is still open or has been acknowledged.
  status: 'open' | 'acknowledged';
  // When the alert was created.
  createdAt: string;
  // Who acknowledged it, or null.
  acknowledgedBy: string | null;
  // Counts of how the alert was delivered, by channel and outcome.
  deliveries: { inApp: number; emailDelivered: number; emailFailed: number; emailSkipped: number };
}

// One delivery attempt of an alert to a person.
export interface Delivery {
  // Who the alert was sent to.
  recipient: string;
  // That person's role.
  role: Role;
  // How it was sent: in the app or by e-mail.
  channel: 'in_app' | 'email';
  // The outcome of the attempt.
  status: 'delivered' | 'failed' | 'skipped';
  // The reason for a failure or skip, or null.
  detail: string | null;
  // When the attempt was made.
  deliveredAt: string;
}

// A fleet-wide analysis run that is in progress or finished.
export interface FleetJob {
  // Unique job identifier.
  id: string;
  // Where the job is in its life.
  status: 'running' | 'completed' | 'failed';
  // When the job started.
  startedAt: string;
  // When the job finished, or null while it runs.
  finishedAt: string | null;
  // How many engines the job covers.
  total: number;
  // How many engines are done.
  completed: number;
  // How many engines failed.
  failed: number;
  // The error text if the job failed, or null.
  error: string | null;
  // Who started the job, or null.
  requestedBy: string | null;
}

// Every state a sensor-data batch can be in, from upload to finish.
export type BatchStatus =
  // The upload, validation and import states.
  | 'uploaded' | 'validating' | 'validation_failed' | 'importing' | 'analyzing'
  // The analysis and the final outcome states.
  | 'completed' | 'partially_analyzed' | 'failed';

// One problem found while validating a batch.
export interface BatchIssue {
  // A short code for the kind of problem.
  code: string;
  // The problem in words.
  message: string;
  // The column involved, or null.
  column: string | null;
  // The row numbers involved.
  rows: number[];
  // How many rows are affected.
  count: number;
}

// One uploaded sensor-data batch.
export interface Batch {
  // Unique batch identifier, e.g. "B-001".
  id: string;
  // The original file name.
  filename: string;
  // The file size in bytes.
  fileSize: number;
  // Who uploaded the file.
  uploadedBy: string;
  // The current processing state.
  status: BatchStatus;
  // When the file was received.
  receivedAt: string;
  // When processing started, or null.
  processingStartedAt: string | null;
  // When the rows were imported, or null.
  importedAt: string | null;
  // When processing finished, or null.
  completedAt: string | null;
  // Rows in the file.
  totalRows: number;
  // Rows that passed validation.
  validRows: number;
  // Rows that were rejected.
  rejectedRows: number;
  // Rows stored in the database.
  importedRows: number;
  // Rows already present, so they were skipped.
  duplicateRows: number;
  // Engines in the file.
  totalEngines: number;
  // Engines seen for the first time.
  newEngines: number;
  // Engines that already existed and received new data.
  updatedEngines: number;
  // Engines that need an assessment.
  enginesToAnalyze: number;
  // Engines assessed so far.
  analyzedEngines: number;
  // Engines whose assessment failed.
  failedEngines: number;
  // Engines with too few cycles for an assessment.
  insufficientEngines: number;
  // A short message when the batch failed, or null.
  errorSummary: string | null;
  // The earlier batch this file duplicates, or null.
  duplicateOf: string | null;
  // Only on a single batch (detail view):
  fileHash?: string;
  // Columns that were in the file but are not used.
  ignoredColumns?: string[];
  // The validation problems, listed in the detail view.
  issues?: BatchIssue[];
}

// The result state of one engine inside a batch.
export type EngineResultStatus = 'pending' | 'analyzed' | 'failed' | 'insufficient_data' | 'no_new_data';

// What happened to one engine during a batch.
export interface BatchEngineResult {
  // The engine identifier.
  engineId: string;
  // Whether the engine was seen for the first time in this batch.
  isNewEngine: boolean;
  // Readings added from this batch.
  newReadings: number;
  // Readings skipped because they were already stored.
  duplicateReadings: number;
  // The first flight cycle in this batch, or null.
  firstCycle: number | null;
  // The last flight cycle in this batch, or null.
  lastCycle: number | null;
  // The result state of this engine.
  status: EngineResultStatus;
  // The assessment created for this engine, or null.
  analysisId: string | null;
  // The risk level of that assessment, or null.
  risk: RiskLevel | null;
  // The health score of that assessment, or null.
  healthScore: number | null;
  // The remaining life of that assessment, or null.
  rul: number | null;
  // The error text if the assessment failed, or null.
  error: string | null;
  // When this engine's analysis started, or null.
  startedAt: string | null;
  // When this engine's analysis finished, or null.
  completedAt: string | null;
}

// A batch together with what happened to each of its engines.
export interface BatchDetail {
  // The batch itself.
  batch: Batch;
  // One result per engine in the batch.
  engines: BatchEngineResult[];
}

// The fleet overview numbers the supervisor and administrator dashboards show.
export interface FleetSummary {
  // How many engines are in the fleet.
  total: number;
  // How many engines sit at each risk level.
  counts: Record<RiskLevel, number>;
  // How many engines have never been assessed.
  unanalyzed: number;
  // How many engines have newer data than their assessment.
  outdated: number;
  // How many assessments exist in total.
  assessments: number;
  // Batch counts and the newest batch.
  batches: { total: number; imported: number; latest: Batch | null };
  // The fleet-wide analysis run, or null if none.
  job: FleetJob | null;
}

// One column of the data dictionary (backend/app/domain/sensors.py): an operating setting or a sensor.
export interface MeasurementInfo {
  // The internal key used by the database and the API, e.g. "sensor_3" or "setting_2".
  key: string;
  // The engineering symbol, which is also the column name in uploaded files, e.g. "T30" or "Mach".
  symbol: string;
  // The readable name, e.g. "Total temperature at HPC outlet".
  name: string;
  // The unit of measurement, e.g. "°R"; empty for a pure number such as a ratio.
  unit: string;
}

// Reference data the pages read when they start.
export interface Meta {
  // The 21 engine sensors: the engine's measured response.
  sensors: MeasurementInfo[];
  // The 3 operating settings: the flight condition of a cycle (altitude, Mach number, throttle resolver angle).
  operatingSettings: MeasurementInfo[];
  // The maintenance actions that can be recorded.
  maintenanceActions: string[];
  // The roles that exist.
  roles: Role[];
  // The risk levels, lowest to highest.
  riskLevels: RiskLevel[];
  disclaimer: string; // shown once per page and per report
  languageModelExplanations: boolean; // true when Groq rewrites the built-in wording of the analyses people open
  // The text shown when no single sensor stands out.
  noSignificantFactor: string;
  // The minimum flight cycles needed before an assessment.
  minCyclesForAnalysis: number;
  // The upload rules: the required columns, the allowed subsets, and the size limit in megabytes.
  batchUpload: { requiredColumns: string[]; supportedSubsets: string[]; maxUploadMb: number };
}

// The health of the platform's parts, shown on the admin status card.
export interface SystemStatus {
  // Whether the database answers.
  database: 'ok' | 'unavailable';
  // Whether the AI engine is ready.
  aiEngine: 'ready' | 'unavailable';
  // The version of the prediction model.
  modelVersion: string;
  // Which service writes the explanations.
  narrator: 'groq' | 'template';
  // Whether e-mail is configured.
  email: 'smtp' | 'disabled';
  // Totals of the main records.
  counts: { users: number; engines: number; observations: number; batches: number; assessments: number };
}

// One point on a sensor chart.
export interface TelemetryPoint {
  // The flight cycle of the reading.
  cycle: number;
  // The sensor value.
  value: number;
  batchId: string | null; // the batch that supplied this observation
}

// One row in the report list.
export interface ReportRow {
  // Unique report identifier.
  id: string;
  // The engine the report is about.
  engineId: string;
  // The assessment the report is based on.
  analysisId: string;
  // Who generated the report.
  generatedBy: string;
  // When it was generated.
  generatedAt: string;
  // The PDF file name.
  filename: string;
  // The PDF size in bytes.
  sizeBytes: number;
}
