// Presentation rules for sensor-data batches. Everything here is derived from the backend's real status and counts;
// no stage, percentage or message is simulated. Pure functions with no React, tested in lib/batches.test.ts.

// The batch and status types used below.
import type { Batch, BatchStatus, EngineResultStatus } from '../types';
// "1 engine" or "3 engines", and file sizes such as "2.0 MB".
import { countLabel, formatBytes } from './format';

// The statuses in which a batch is still being processed.
export const ACTIVE_BATCH_STATUSES: readonly BatchStatus[] = ['uploaded', 'validating', 'importing', 'analyzing'];

// True while a batch is still being processed (so the page should keep watching it).
export function isBatchActive(status: BatchStatus): boolean {
  // Check whether the status is one of the active ones.
  return ACTIVE_BATCH_STATUSES.includes(status);
}

// The text shown for each batch status.
export const BATCH_STATUS_LABELS: Record<BatchStatus, string> = {
  // The file has arrived and is waiting to be checked.
  uploaded: 'Received',
  // The file is being checked.
  validating: 'Validating',
  // The file was rejected.
  validation_failed: 'Validation failed',
  // The valid rows are being stored.
  importing: 'Importing',
  // The affected engines are being analysed.
  analyzing: 'Analysing',
  // Every engine analysis succeeded.
  completed: 'Completed',
  // Some engine analyses succeeded and some failed.
  partially_analyzed: 'Partially analysed',
  // Processing stopped.
  failed: 'Failed',
};

// A colour family used for badges: neutral, info (blue), success (green), warning (amber) or danger (red).
export type Tone = 'neutral' | 'info' | 'success' | 'warning' | 'danger';

// The colour family of each batch status.
export const BATCH_STATUS_TONES: Record<BatchStatus, Tone> = {
  // The working states are blue.
  uploaded: 'info', validating: 'info', importing: 'info', analyzing: 'info',
  // Completed is green; partial is amber; rejected and failed are red.
  completed: 'success', partially_analyzed: 'warning', validation_failed: 'danger', failed: 'danger',
};

// The text shown for each engine's outcome inside a batch.
export const ENGINE_RESULT_LABELS: Record<EngineResultStatus, string> = {
  // Waiting for the analysis to run.
  pending: 'Waiting for analysis',
  // The analysis succeeded.
  analyzed: 'Analysed',
  // The analysis failed.
  failed: 'Analysis failed',
  // Too few cycles to assess.
  insufficient_data: 'Needs more cycles',
  // Nothing new arrived for this engine.
  no_new_data: 'No new observations',
};

// The colour family of each engine outcome.
export const ENGINE_RESULT_TONES: Record<EngineResultStatus, Tone> = {
  // Waiting is blue, success green, failure red, too little data amber, nothing new grey.
  pending: 'info', analyzed: 'success', failed: 'danger', insufficient_data: 'warning', no_new_data: 'neutral',
};

// How far the analysis of a batch has got.
export interface AnalysisProgress {
  done: number; // engines with an outcome
  total: number; // engines that needed analysis
  remaining: number; // engines still waiting
  percent: number; // done as a percentage, rounded
}

/** Engines with new observations that already have an outcome (analysed, failed or too little data). */
export function analysisProgress(batch: Batch): AnalysisProgress {
  // Total engines that need analysis.
  const total = batch.enginesToAnalyze;
  // Engines that already have an outcome of any kind.
  const done = batch.analyzedEngines + batch.failedEngines + batch.insufficientEngines;
  // Remaining is never negative; percent is zero when there is nothing to analyse.
  return { done, total, remaining: Math.max(0, total - done), percent: total ? Math.round((done / total) * 100) : 0 };
}

// The state of one processing step.
export type StageState = 'pending' | 'active' | 'done' | 'warning' | 'failed' | 'skipped';

// One of the six visible processing steps.
export interface Stage {
  key: 'receive' | 'validate' | 'import' | 'analyse' | 'update' | 'complete'; // which step
  label: string; // the readable name of the step
  state: StageState; // how far it has got
  detail: string | null; // a short line of detail, or null
}

// Formats a whole number with thousands separators, in British style.
const count = (n: number) => n.toLocaleString('en-GB');

// The readable name of each processing step.
const LABELS: Record<Stage['key'], string> = {
  // Receiving the file.
  receive: 'Receiving file',
  // Checking the values.
  validate: 'Validating data',
  // Storing the observations.
  import: 'Importing observations',
  // Running the analysis.
  analyse: 'Analysing engines',
  // Updating the fleet assessments.
  update: 'Updating fleet assessments',
  // Finishing the batch.
  complete: 'Completing the batch',
};

// Builds one stage, filling in its readable label.
const stage = (key: Stage['key'], state: StageState, detail: string | null = null): Stage =>
  // Build one stage: its key, its readable label, its state and its detail line.
  ({ key, label: LABELS[key], state, detail });

// The import transaction records the counts, so a batch that stopped with rows counted had passed validation.
// True when validation passed: the batch was not rejected and had rows.
const passedValidation = (batch: Batch) => batch.status !== 'validation_failed' && batch.totalRows > 0;
// True when processing stopped before any rows were imported.
const stoppedBeforeImport = (batch: Batch) => batch.status === 'failed' && batch.importedAt === null;

// Works out the state of the validation step.
function validateStage(batch: Batch): Stage {
  // Rejected: say how many problems were found, or that the file was rejected.
  if (batch.status === 'validation_failed') {
    // A rejected file or a missing result: show the first problem found.
    return stage('validate', 'failed', batch.issues?.length ? `${countLabel(batch.issues.length, 'problem')} found` : 'The file was rejected');
  }
  // Not started yet.
  if (batch.status === 'uploaded') return stage('validate', 'pending');
  // In progress.
  if (batch.status === 'validating') return stage('validate', 'active', 'Checking the columns and every value');
  // Failed before validation could finish.
  if (!passedValidation(batch)) return stage('validate', 'failed', batch.errorSummary);
  // Passed: say how many valid rows and engines there were.
  return stage('validate', 'done', `${countLabel(batch.validRows, 'valid row')} for ${countLabel(batch.totalEngines, 'engine')}`);
}

// Works out the state of the import step.
function importStage(batch: Batch): Stage {
  // Currently storing the readings.
  if (batch.status === 'importing') return stage('import', 'active', 'Storing the original sensor readings');
  // Imported: say how many were stored, and how many repeats were skipped.
  if (batch.importedAt !== null) {
    // The repeat note is added only when some rows were already stored.
    const repeats = batch.duplicateRows ? ` · ${countLabel(batch.duplicateRows, 'row')} already stored` : '';
    // Imported: say how many rows were stored and how many repeats were skipped.
    return stage('import', 'done', `${countLabel(batch.importedRows, 'new observation')} stored${repeats}`);
  }
  // Processing stopped after validation but before the import.
  if (stoppedBeforeImport(batch) && passedValidation(batch)) return stage('import', 'failed', 'Nothing was imported');
  // Otherwise it waits (while processing) or is skipped (when it never reached this step).
  return stage('import', isBatchActive(batch.status) ? 'pending' : 'skipped');
}

// Works out the states of the analysis step and the fleet-update step together.
function analysisStages(batch: Batch): [Stage, Stage] {
  // Analysis is running: show how many engines have been processed so far.
  if (batch.status === 'analyzing') {
    // The progress counts for the running analysis.
    const { done, total } = analysisProgress(batch);
    // Analysis is running: show how many engines are done.
    return [stage('analyse', 'active', `${count(done)} of ${countLabel(total, 'engine')} processed`),
      // The fleet update is running: show how many assessments were saved.
      stage('update', 'active', `${countLabel(batch.analyzedEngines, 'assessment')} saved`)];
  }
  // Not reached yet, or still processing earlier steps: pending, or skipped when nothing was imported.
  if (batch.importedAt === null || isBatchActive(batch.status)) {
    // Choose the state from whether the batch is still active.
    const state = isBatchActive(batch.status) ? 'pending' : 'skipped';
    // Still processing or never reached: both steps wait, or are skipped.
    return [stage('analyse', state), stage('update', state)];
  }
  // Nothing needed analysis: both steps are done.
  if (batch.enginesToAnalyze === 0) {
    // Nothing needed analysis: both steps are done.
    return [stage('analyse', 'done', 'No engine received new observations'), stage('update', 'done', 'Nothing to update')];
  }
  // True when every engine that was analysed failed (no success at all).
  const nothingAnalysed = batch.analyzedEngines === 0 && batch.failedEngines > 0;
  // Build the outcome sentence, starting with the number analysed.
  const outcome = [`${count(batch.analyzedEngines)} analysed`];
  // Add the failure count when there were failures.
  if (batch.failedEngines) outcome.push(`${count(batch.failedEngines)} failed`);
  // Add the count of engines that need more cycles.
  if (batch.insufficientEngines) outcome.push(`${count(batch.insufficientEngines)} need more cycles`);
  // The analysis step is failed when nothing succeeded, a warning when some failed, otherwise done.
  return [stage('analyse', nothingAnalysed ? 'failed' : batch.failedEngines ? 'warning' : 'done', outcome.join(' · ')),
    // The update step follows the same logic.
    stage('update', nothingAnalysed ? 'failed' : 'done', `${countLabel(batch.analyzedEngines, 'assessment')} updated`)];
}

// Works out the state of the final step, from the batch's final status.
function completeStage(batch: Batch): Stage {
  // Choose the state and message from the status.
  switch (batch.status) {
    // Rejected: nothing was imported.
    case 'validation_failed': return stage('complete', 'failed', 'Rejected: nothing was imported');
    // Failed: show the stored error text.
    case 'failed': return stage('complete', 'failed', batch.errorSummary);
    // Partly done: a warning, with the retry option.
    case 'partially_analyzed': return stage('complete', 'warning', 'Completed with failed analyses: retry available');
    // Everything succeeded.
    case 'completed': return stage('complete', 'done', 'Batch completed');
    // Still in progress: pending.
    default: return stage('complete', 'pending');
  }
}

/** The six processing stages of a batch. `uploading` is true while the file is still being sent. */
export function batchStages(batch: Batch | null, uploading = false): Stage[] {
  // No batch yet: the first step is active while the file is sent, and every other step waits.
  if (!batch) {
    // No batch yet: the first step is active while the file is sent, the rest wait.
    return [stage('receive', uploading ? 'active' : 'pending'), stage('validate', 'pending'), stage('import', 'pending'),
      // The remaining steps all wait.
      stage('analyse', 'pending'), stage('update', 'pending'), stage('complete', 'pending')];
  }
  // A batch exists: the file has been received, so the first step is done; the rest come from the helpers above.
  return [stage('receive', 'done', `${batch.filename} · ${formatBytes(batch.fileSize)}`), validateStage(batch),
    // A batch exists: receiving is done; the other stages come from the helpers above.
    importStage(batch), ...analysisStages(batch), completeStage(batch)];
}
