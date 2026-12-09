// Unit tests for lib/batches.ts: the progress numbers and the processing stages for each batch status.
// Run with npm test from the frontend folder.

// The test framework functions: grouping, one test, and the checks.
import { describe, expect, it } from 'vitest';
// The functions under test.
import { analysisProgress, batchStages } from './batches';
// The sample batch builder.
import { batch } from '../test/fixtures';

// Reduces a list of stages to just their states, so a test can compare the sequence in one line.
const states = (stages: ReturnType<typeof batchStages>) => stages.map(s => s.state);

// The group of tests for the stages.
describe('batchStages: every stage comes from the backend status and counts', () => {
  // Only the upload is shown while the file is being sent.
  it('shows only the upload while the file is being sent', () => {
    // The first stage is active; the other five wait.
    expect(states(batchStages(null, true))).toEqual(['active', 'pending', 'pending', 'pending', 'pending', 'pending']);
  });

  // Validation and import states follow the batch status.
  it('follows validation and import', () => {
    // A batch that is validating.
    const validating = batch({ status: 'validating', importedAt: null, completedAt: null, totalRows: 0, validRows: 0 });
    // Receiving is done and validation is active.
    expect(states(batchStages(validating))).toEqual(['done', 'active', 'pending', 'pending', 'pending', 'pending']);
    // A batch that is importing.
    const importing = batch({ status: 'importing', importedAt: null, completedAt: null });
    // Its stages.
    const stages = batchStages(importing);
    // Validation is done and import is active.
    expect(states(stages)).toEqual(['done', 'done', 'active', 'pending', 'pending', 'pending']);
    // The validation detail names the valid rows and the engines.
    expect(stages[1].detail).toBe('1,200 valid rows for 3 engines');
  });

  // While analysing, the stages show the real counts.
  it('reports real engine progress while analysing', () => {
    // A batch with 707 engines to analyse, 312 finished so far.
    const analysing = batch({ status: 'analyzing', completedAt: null, enginesToAnalyze: 707, analyzedEngines: 300, failedEngines: 2, insufficientEngines: 10 });
    // Its stages.
    const stages = batchStages(analysing);
    // Three steps are done, the analysis and the update are active, and completion waits.
    expect(states(stages)).toEqual(['done', 'done', 'done', 'active', 'active', 'pending']);
    // The analysis detail counts the finished engines.
    expect(stages[3].detail).toBe('312 of 707 engines processed');
    // The update detail counts the saved assessments.
    expect(stages[4].detail).toBe('300 assessments saved');
    // The progress numbers: 312 done, 707 in total, 395 remaining, 44 percent.
    expect(analysisProgress(analysing)).toEqual({ done: 312, total: 707, remaining: 395, percent: 44 });
  });

  // The final stage depends on how the batch ended.
  it('completes, partially completes or fails', () => {
    // A completed batch: every stage is done.
    expect(states(batchStages(batch()))).toEqual(['done', 'done', 'done', 'done', 'done', 'done']);
    // A partly analysed batch: the analysis and the completion carry warnings.
    const partial = batchStages(batch({ status: 'partially_analyzed', analyzedEngines: 2, failedEngines: 1 }));
    // The states of the partly analysed batch.
    expect(states(partial)).toEqual(['done', 'done', 'done', 'warning', 'done', 'warning']);
    // The completion text offers a retry.
    expect(partial[5].detail).toContain('retry available');
    // A failed batch with no engine analysed: the analysis, update and completion fail.
    const nothing = batchStages(batch({ status: 'failed', analyzedEngines: 0, failedEngines: 3, errorSummary: 'AI engine down' }));
    // The states of the failed batch.
    expect(states(nothing)).toEqual(['done', 'done', 'done', 'failed', 'failed', 'failed']);
  });

  // A rejected file stops after validation: nothing is imported.
  it('shows a rejected file as failed validation with nothing imported', () => {
    // A batch rejected with two listed problems.
    const rejected = batch({
      // The rejected batch: nothing was imported and two problems were found.
      status: 'validation_failed', importedAt: null, importedRows: 0, validRows: 1198, rejectedRows: 2,
      // The first listed problem: a non-numeric value in sensor 12.
      issues: [{ code: 'non_numeric', message: 'phi contains non-numeric data at row 48.', column: 'phi', rows: [48], count: 1 },
        // The second listed problem: a missing column.
        { code: 'missing_column', message: 'P30 is missing from the uploaded file.', column: 'P30', rows: [], count: 0 }],
    });
    // Its stages.
    const stages = batchStages(rejected);
    // Validation fails and every later stage is skipped.
    expect(states(stages)).toEqual(['done', 'failed', 'skipped', 'skipped', 'skipped', 'failed']);
    // The validation detail counts the problems.
    expect(stages[1].detail).toBe('2 problems found');
  });

  // Processing that failed before the import shows the stage that stopped.
  it('marks the stage that stopped when processing failed before the import', () => {
    // A batch that failed before anything was stored.
    const stopped = batch({ status: 'failed', importedAt: null, importedRows: 0, errorSummary: 'Nothing was imported.' });
    // Import is the stage that failed.
    expect(states(batchStages(stopped))).toEqual(['done', 'done', 'failed', 'skipped', 'skipped', 'failed']);
  });
});
