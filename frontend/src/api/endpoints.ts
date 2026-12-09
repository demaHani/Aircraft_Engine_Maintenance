// Every backend call the frontend makes, in one object: `api`. Each entry calls one backend route and returns the useful part of the answer.
// Pages and hooks call api.something(...); none of them builds URLs or calls fetch() themselves.

// The request helpers from client.ts (request sends JSON, download saves a file) and the session, which tells the
// browser's other tabs about a sign-in or sign-out.
import { download, request, session } from './client';
// The answer types, so the editor knows the shape of each answer.
import type {
  // Record types used in the answers: alerts, assessments, batches and engines.
  AlertLogEntry, AlertRule, Analysis, Batch, BatchDetail, Delivery, Engine, FleetJob, FleetSummary, MaintenanceRecord,
  // More record types: fleet jobs, maintenance, notifications, reports, system status, telemetry and users.
  Meta, Notification, ReportRow, Role, SystemStatus, TelemetryPoint, User,
// Where those types are defined.
} from '../types';

// The fields needed to create an account.
export interface NewUser {
  // Full name.
  name: string;
  // Sign-in name.
  username: string;
  // Temporary password.
  password: string;
  // The role given to the account.
  role: Role;
  // Whether the account starts active.
  status: 'Active' | 'Disabled';
  // Optional e-mail address.
  email?: string;
}

// The fields that can be changed on an account; any field left out is not changed.
export interface UserChanges {
  // New full name.
  name?: string;
  // New e-mail address, or null to remove it.
  email?: string | null;
  // New role.
  role?: Role;
  // New password.
  password?: string;
}

// The fields that can be changed on an alert rule; any field left out is not changed.
export interface RuleChanges {
  // Turn the rule on or off.
  enabled?: boolean;
  // New numeric limit.
  threshold?: number;
  // New minimum risk level.
  minRisk?: string;
  // New severity.
  severity?: string;
  // New list of roles that receive alerts.
  recipientRoles?: Role[];
}

// One page of the batch list.
export interface BatchPage {
  // The batches on this page.
  batches: Batch[];
  // How many batches exist in total.
  total: number;
  // The page number shown.
  page: number;
  // How many batches each page holds.
  pageSize: number;
}

// The object holding every backend call; each property is one call.
export const api = {
  // ---- auth
  // Sign in: the server checks the username and password, answers with the user, and sets the HttpOnly sign-in
  // cookie. The browser's other tabs share that cookie, so they are told.
  login: (username: string, password: string) =>
    // Send the username and password; on success, tell the other tabs and return the user.
    request<{ user: User }>('/auth/login', { method: 'POST', body: { username, password } })
      .then(r => { session.announceChange(); return r.user; }),
  // Ask who is signed in on this browser: the user, or null when nobody is.
  me: () => request<{ user: User | null }>('/auth/me').then(r => r.user),
  // Sign out: the server ends the sign-in and deletes the cookie; the other tabs are told.
  logout: () => request<{ ok: boolean }>('/auth/logout', { method: 'POST' }).then(() => session.announceChange()),
  // Fetch the reference data (sensors, roles, risk levels, upload rules).
  meta: () => request<Meta>('/meta'),

  // ---- engines
  // Fetch every engine in the fleet and return the list.
  engines: () => request<{ engines: Engine[] }>('/engines').then(r => r.engines),
  // Fetch one engine with its recorded cycles and counts.
  engine: (id: string) =>
    // Answer type: the engine, its recorded cycles, and its assessment and maintenance counts.
    request<{ engine: Engine; recordedCycles: number; analysisCount: number; maintenanceCount: number }>(`/engines/${id}`),
  // Fetch the readings of one sensor for one engine; a limit keeps only the newest readings.
  telemetry: (id: string, sensor: string, limit: number | null) =>
    // Build the address with an optional limit, then return only the readings.
    request<{ points: TelemetryPoint[] }>(`/engines/${id}/telemetry/${sensor}${limit ? `?limit=${limit}` : ''}`).then(r => r.points),
  // Fetch the saved assessments of one engine.
  analyses: (id: string) => request<{ analyses: Analysis[] }>(`/engines/${id}/analyses`).then(r => r.analyses),
  // Run a new assessment of one engine and return it.
  analyze: (id: string) => request<{ analysis: Analysis }>(`/engines/${id}/analyses`, { method: 'POST' }).then(r => r.analysis),
  // Ask for the language model's wording of one assessment and return the updated assessment.
  explainAnalysis: (engineId: string, analysisId: string) =>
    // POST the request for wording and return the updated assessment.
    request<{ analysis: Analysis }>(`/engines/${engineId}/analyses/${analysisId}/explanation`, { method: 'POST' }).then(r => r.analysis),
  // Fetch the maintenance records of one engine.
  maintenance: (id: string) => request<{ records: MaintenanceRecord[] }>(`/engines/${id}/maintenance`).then(r => r.records),
  // Save a new maintenance record for one engine and return it.
  logMaintenance: (id: string, body: { action: string; notes: string; date: string }) =>
    // POST the new record and return the saved record.
    request<{ record: MaintenanceRecord }>(`/engines/${id}/maintenance`, { method: 'POST', body }).then(r => r.record),
  // Download the engine's PDF report, saved as AeroGuard_<id>.pdf.
  downloadReport: (id: string) => download(`/engines/${id}/report.pdf`, `AeroGuard_${id}.pdf`),

  // ---- sensor-data batches
  // Fetch one page of the batch list.
  batches: (page: number, pageSize: number) => request<BatchPage>(`/batches?page=${page}&pageSize=${pageSize}`),
  // Fetch one batch with its per-engine results.
  batch: (id: string) => request<BatchDetail>(`/batches/${id}`),
  // Upload a CSV file as a new batch: the file is wrapped in form data, then the new batch is returned.
  uploadBatch: (file: File) => {
    // Build the form that carries the file.
    const form = new FormData();
    // Put the file under the field name "file".
    form.append('file', file);
    // Send the form and return the new batch.
    return request<{ batch: Batch }>('/batches', { method: 'POST', body: form }).then(r => r.batch);
  },
  // Retry the analyses that failed in a batch and return the updated batch.
  retryBatch: (id: string) => request<{ batch: Batch }>(`/batches/${id}/retry`, { method: 'POST' }).then(r => r.batch),
  // Download the blank CSV template with the required columns.
  downloadTemplate: () => download('/batches/template.csv', 'aeroguard_sensor_batch_template.csv'),

  // ---- fleet oversight
  // Fetch the fleet overview numbers.
  fleetSummary: () => request<FleetSummary>('/fleet/summary'),
  // Fetch the ten engines that most need attention.
  attention: () => request<{ engines: Engine[] }>('/fleet/attention?limit=10').then(r => r.engines),
  // Start a fleet-wide analysis run and return the job.
  startFleetAnalysis: () => request<{ job: FleetJob }>('/fleet/analysis', { method: 'POST' }).then(r => r.job),
  // Fetch the latest fleet-wide analysis run, or null if none.
  fleetJob: () => request<{ job: FleetJob | null }>('/fleet/analysis').then(r => r.job),
  // Fetch the twenty newest maintenance records, each with the engine's current risk.
  recentMaintenance: () =>
    // Answer type: each maintenance record together with the engine's current risk.
    request<{ records: (MaintenanceRecord & { engineRisk: Analysis['risk'] | null })[] }>('/maintenance/recent?limit=20').then(r => r.records),
  // Fetch counts of engines with and without maintenance records.
  maintenanceSummary: () =>
    // Answer type: counts of engines with and without records, and the total number of events.
    request<{ enginesWithRecords: number; enginesWithoutRecords: number; totalEvents: number }>('/maintenance/summary'),
  // Fetch the list of generated reports.
  reports: () => request<{ reports: ReportRow[] }>('/reports').then(r => r.reports),

  // ---- notifications
  // Fetch the notifications for the signed-in person and the unread count.
  notifications: (limit: number) =>
    // The newest `limit` notifications, and the unread and total counts of the whole inbox.
    request<{ notifications: Notification[]; unread: number; total: number }>(`/notifications?limit=${limit}`),
  // Mark one notification as read.
  markRead: (id: string) => request<{ ok: boolean }>(`/notifications/${id}/read`, { method: 'POST' }),
  // Mark every notification as read.
  markAllRead: () => request<{ ok: boolean }>('/notifications/read-all', { method: 'POST' }),
  // Acknowledge an alert so the team knows someone has taken it.
  acknowledge: (alertId: string) => request<{ alertId: string }>(`/alerts/${alertId}/acknowledge`, { method: 'POST' }),

  // ---- administration
  // Fetch every account.
  users: () => request<{ users: User[] }>('/users').then(r => r.users),
  // Create an account and return it.
  createUser: (body: NewUser) => request<{ user: User }>('/users', { method: 'POST', body }).then(r => r.user),
  // Change an account and return it.
  updateUser: (id: string, body: UserChanges) => request<{ user: User }>(`/users/${id}`, { method: 'PATCH', body }).then(r => r.user),
  // Enable or disable an account and return it.
  setUserStatus: (id: string, status: 'enable' | 'disable') =>
    // The enabled or disabled account returned by the server.
    request<{ user: User }>(`/users/${id}/${status}`, { method: 'POST' }).then(r => r.user),
  // Fetch every alert rule.
  alertRules: () => request<{ rules: AlertRule[] }>('/alert-rules').then(r => r.rules),
  // Change one alert rule and return it.
  updateRule: (id: string, body: RuleChanges) => request<{ rule: AlertRule }>(`/alert-rules/${id}`, { method: 'PATCH', body }).then(r => r.rule),
  // Fetch the newest fifty alerts for the alert log.
  alertLog: () => request<{ alerts: AlertLogEntry[] }>('/alerts?limit=50').then(r => r.alerts),
  // Fetch the delivery attempts of one alert.
  deliveries: (alertId: string) => request<{ deliveries: Delivery[] }>(`/alerts/${alertId}/deliveries`).then(r => r.deliveries),
  // Fetch the platform health status for the admin status card.
  systemStatus: () => request<SystemStatus>('/system/status'),
};
