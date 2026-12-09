// Response builders for frontend tests, shaped exactly like the backend's JSON (see types.ts).
// Each builder returns a complete sample object; a test passes only the fields it cares about as overrides.

// The types of the objects built here.
import type { Analysis, Batch, BatchDetail, Engine, FleetSummary, Meta, Notification, RiskLevel } from '../types';

// A sample batch: three engines, completed, with 1200 valid rows. `overrides` replaces any field.
export function batch(overrides: Partial<Batch> = {}): Batch {
  // The object returned: a sample batch with the fields the backend sends.
  return {
    // The identity, file details, sender and status of the batch.
    id: 'B-001', filename: 'fleet_export.csv', fileSize: 2_048_000, uploadedBy: 'Sam Supervisor', status: 'completed',
    // The times the batch was received, started, imported and completed.
    receivedAt: '2026-11-26T22:00:00+00:00', processingStartedAt: '2026-11-26T22:00:01+00:00',
    // The times the batch was received, started, imported and completed (continued).
    importedAt: '2026-11-26T22:00:05+00:00', completedAt: '2026-11-26T22:04:00+00:00',
    // The row counts: total, valid, rejected, imported and duplicate rows.
    totalRows: 1200, validRows: 1200, rejectedRows: 0, importedRows: 1200, duplicateRows: 0,
    // The engine counts: total, new, updated and to analyse.
    totalEngines: 3, newEngines: 3, updatedEngines: 0, enginesToAnalyze: 3,
    // The analysis counts, the error text and the duplicate reference.
    analyzedEngines: 3, failedEngines: 0, insufficientEngines: 0, errorSummary: null, duplicateOf: null,
    // Replace any field the test supplies.
    ...overrides,
  };
}

// A batch together with its engine results (none by default).
export function batchDetail(overrides: Partial<Batch> = {}, engines: BatchDetail['engines'] = []): BatchDetail {
  // The batch part is built with the overrides; the engine list is given as is.
  return { batch: batch(overrides), engines };
}

// A sample assessment: High risk, 42 cycles of remaining life, linked to batch B-014.
export function analysis(overrides: Partial<Analysis> = {}): Analysis {
  // The object returned: a sample assessment.
  return {
    // The identity, time, trigger and cycle of the assessment.
    id: 'a1', engineId: 'FD001_1', timestamp: '2026-11-26T22:04:00+00:00', trigger: 'Batch Analysis', cycle: 150,
    // The remaining life, Health Score and its colour band, risk level and recommended action.
    rul: 42, healthScore: 59.5, healthBand: 'High', risk: 'High', anomalyFlag: false, actionLabel: 'Prioritize maintenance inspection',
    // The full recommendation text.
    recommendation: 'Prioritize maintenance inspection (within the next 5 to 10 flight cycles).',
    // The summary, the wording source, the batch and the factors.
    summary: 'FD001_1 is rated High risk.', explanationSource: 'template', batchId: 'B-014', factors: [],
    // Replace any field the test supplies.
    ...overrides,
  };
}

// A sample engine: FD001_1 with the sample assessment and a current state.
export function engine(overrides: Partial<Engine> = {}): Engine {
  // The object returned: a sample engine.
  return {
    // The identity, dataset, type and operating conditions of the engine.
    id: 'FD001_1', engineNumber: 1, dataset: 'FD001', type: 'Turbofan Engine', operatingConditions: 1,
    // The current cycle, the newest data receipt, and the assessment.
    currentCycle: 150, latestData: { batchId: 'B-014', receivedAt: '2026-11-26T22:00:00+00:00' },
    // The latest assessment, the state, and any field the test supplies.
    analysis: analysis(), assessment: 'current', ...overrides,
  };
}

// An engine of a sample fleet, named like the backend names engines (dataset_unit, e.g. "FD002_103"). With a risk level it
// has an assessment with the given Health Score and RUL; without one it has never been assessed.
export function fleetEngine(id: string, risk?: RiskLevel, figures: { healthScore?: number; rul?: number } = {}): Engine {
  // The dataset and the unit number are the two parts of the id.
  const [dataset, unit] = id.split('_');
  // The engine, assessed or not.
  return engine({
    // The identity taken from the id.
    id, dataset, engineNumber: Number(unit),
    // The assessment with the given risk and figures, or none.
    analysis: risk ? analysis({ engineId: id, risk, ...figures }) : null,
    // "current" when assessed, "none" otherwise.
    assessment: risk ? 'current' : 'none',
  });
}

// A sample notification: an unread, open Critical alert about FD001_1. `overrides` replaces any field.
export function notification(overrides: Partial<Notification> = {}): Notification {
  // The object returned: a sample inbox item.
  return {
    // The delivery and alert ids, the severity, and the engine or batch it is about.
    id: 'd1', alertId: 'a1', severity: 'Critical', engineId: 'FD001_1', batchId: null,
    // The text, the kind and the time of the alert.
    event: 'Critical risk classification.', kind: 'engine', timestamp: '2026-11-26T22:04:00+00:00',
    // Unread and open, nobody has acknowledged it, and any field the test supplies.
    read: false, status: 'open', acknowledgedBy: null, acknowledgedAt: null, ...overrides,
  };
}

// An empty fleet summary by default; tests override the counts they need.
export function fleetSummary(overrides: Partial<FleetSummary> = {}): FleetSummary {
  // The object returned: an empty fleet summary.
  return {
    // The fleet totals, the risk counts and the not-yet-assessed counts.
    total: 0, counts: { Low: 0, Medium: 0, High: 0, Critical: 0 }, unanalyzed: 0, outdated: 0, assessments: 0,
    // The batch counts, no job, and any field the test supplies.
    batches: { total: 0, imported: 0, latest: null }, job: null, ...overrides,
  };
}

// The reference lists the pages read at startup: one sensor, the three operating settings, one action, the upload rules,
// and the risk levels.
export const meta: Meta = {
  // One sample sensor.
  sensors: [{ key: 'sensor_3', symbol: 'T30', name: 'Total temperature at HPC outlet', unit: '°R' }],
  // The three operating settings, as the backend describes them: the flight condition of a cycle.
  operatingSettings: [
    // The altitude, in thousands of feet.
    { key: 'setting_1', symbol: 'altitude', name: 'Altitude', unit: 'thousand ft' },
    // The flight Mach number, a ratio without a unit.
    { key: 'setting_2', symbol: 'Mach', name: 'Flight Mach number (true airspeed / local speed of sound)', unit: '' },
    // The throttle resolver angle, a demand without a unit.
    { key: 'setting_3', symbol: 'TRA', name: "Throttle resolver angle (the pilot's thrust-lever demand)", unit: '' },
  ],
  // One sample maintenance action.
  maintenanceActions: ['Visual inspection performed'],
  // The three roles.
  roles: ['engineer', 'supervisor', 'admin'],
  // The four risk levels, from lowest to highest.
  riskLevels: ['Low', 'Medium', 'High', 'Critical'],
  // The disclaimer text.
  disclaimer: 'AeroGuard is a decision-support system.',
  // No language model in the tests.
  languageModelExplanations: false,
  // The text used when no sensor stands out.
  noSignificantFactor: 'No individual sensor contribution exceeded the explanation significance threshold.',
  // The minimum number of cycles for an assessment.
  minCyclesForAnalysis: 5,
  // The upload rules: the required columns (identity, 3 operating settings and 21 sensors), the subsets, and the size limit.
  batchUpload: {
    // The required identity, operating-setting and sensor columns of the upload, named as files write them.
    requiredColumns: ['subset', 'unit', 'cycle', 'altitude', 'Mach', 'TRA',
      // The 21 sensor columns, named by engineering symbol from T2 to W32.
      'T2', 'T24', 'T30', 'T50', 'P2', 'P15', 'P30', 'Nf', 'Nc', 'epr', 'Ps30', 'phi', 'NRf', 'NRc', 'BPR', 'farB',
      'htBleed', 'Nf_dmd', 'PCNfR_dmd', 'W31', 'W32'],
    // The supported data subsets and the upload size limit in megabytes.
    supportedSubsets: ['FD001', 'FD002', 'FD003', 'FD004'], maxUploadMb: 50,
  },
};
