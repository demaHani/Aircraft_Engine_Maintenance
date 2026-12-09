// Frontend test: the Engine Details page with a mocked api, checking what each role sees and the optional AI rewrite.
// Run with npm test from the frontend folder; render draws the page in a fake browser and screen finds what a user sees.

// The test framework: describe groups tests, it is one test, expect checks a result, beforeEach runs before each test, vi replaces modules and functions with fakes.
import { beforeEach, describe, expect, it, vi } from 'vitest';
// The rendering helpers: fireEvent simulates clicks, waitFor waits for a condition.
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
// The page under test.
import EngineDetailsPage from './EngineDetailsPage';
// The real API module, which the tests replace with fakes below.
import { api } from '../api/endpoints';
// Sample analysis, engine and reference data.
import { analysis, engine, meta } from '../test/fixtures';
// Types used for typing the helpers below.
import type { Analysis, Engine, Role } from '../types';

// Replace the real API module with fakes: each endpoint the page can call becomes a vi.fn().
vi.mock('../api/endpoints', () => ({
  // The fake functions the page can call, one per endpoint.
  api: {
    // The fake engine functions the page can call.
    engine: vi.fn(), meta: vi.fn(), analyses: vi.fn(), maintenance: vi.fn(), analyze: vi.fn(), explainAnalysis: vi.fn(),
    // The fake report, telemetry and rewrite functions.
    downloadReport: vi.fn(), telemetry: vi.fn(),
  },
}));
// The typed view of the fake API, so each fake can be given its expected answer.
const mocked = vi.mocked(api);

// Draws the page for one engine as the given role, with the engine answer prepared.
function show(subject: Engine, role: Role = 'engineer') {
  // The engine endpoint answers with the engine and its counts.
  mocked.engine.mockResolvedValue({ engine: subject, recordedCycles: 150, analysisCount: 3, maintenanceCount: 0 });
  // Draw the page.
  render(<EngineDetailsPage engineId={subject.id} role={role} onBack={vi.fn()} onChanged={vi.fn()} />);
}

// Before each test: clear every fake, then give the reference data and empty lists for analyses and maintenance.
beforeEach(() => {
  // Clear all fakes so one test cannot leak answers into the next.
  vi.resetAllMocks();
  // The reference data loads first.
  mocked.meta.mockResolvedValue(meta);
  // No analyses by default.
  mocked.analyses.mockResolvedValue([]);
  // No maintenance records by default.
  mocked.maintenance.mockResolvedValue([]);
});

// The group of tests for the Engine Details page.
describe('EngineDetailsPage', () => {
  // One record is written in the singular.
  it('writes one record in the singular', async () => {
    // An engine with one assessment and one maintenance record.
    mocked.engine.mockResolvedValue({ engine: engine(), recordedCycles: 150, analysisCount: 1, maintenanceCount: 1 });
    // Draw the page.
    render(<EngineDetailsPage engineId="FD001_1" role="engineer" onBack={vi.fn()} onChanged={vi.fn()} />);
    // Both counts read "1 record", not "1 records".
    expect((await screen.findAllByText('1 record')).length).toBe(2);
  });

  // A maintenance record is dated with the user's own date, which differs from the UTC date for part of every day.
  it('dates a new maintenance record with the local date, not the UTC date', async () => {
    // A time zone three hours ahead of UTC, without summer time.
    vi.stubEnv('TZ', 'Asia/Riyadh');
    // Freeze only the clock: 22:30 UTC on 7 December is already 01:30 on 8 December there.
    vi.useFakeTimers({ toFake: ['Date'] });
    // Set the frozen moment.
    vi.setSystemTime(new Date('2026-12-07T22:30:00Z'));
    // The date shown and allowed must be the local one.
    try {
      // An engine without an assessment opens straight onto its tabs.
      show(engine());
      // Open the maintenance log.
      fireEvent.click(await screen.findByRole('button', { name: 'Maintenance Log' }));
      // Open the form.
      fireEvent.click(await screen.findByRole('button', { name: /Log Maintenance Action/ }));
      // The date field, found by its label as a screen reader finds it.
      const date = screen.getByLabelText('Date Performed') as HTMLInputElement;
      // It starts on the local date, and that is also the latest date allowed.
      expect([date.value, date.max]).toEqual(['2026-12-08', '2026-12-08']);
    } finally {
      // Give the real clock and time zone back to the other tests.
      vi.useRealTimers();
      // Remove the time zone override.
      vi.unstubAllEnvs();
    }
  });

  // An engine of a six-condition dataset gets no raw 5-cycle percentage, and the chart explains why its readings jump.
  it('does not compare readings from different flight conditions in the telemetry trend', async () => {
    // No readings are needed for the trend box and the note.
    mocked.telemetry.mockResolvedValue([]);
    // An FD002 engine, which flies in six flight conditions.
    show(engine({ id: 'FD002_7', dataset: 'FD002', operatingConditions: 6 }));
    // Open the Sensor Telemetry tab.
    fireEvent.click(await screen.findByRole('button', { name: 'Sensor Telemetry' }));
    // The trend box says the readings are not comparable instead of giving a percentage.
    expect(await screen.findByText('Not comparable')).toBeTruthy();
    // The note explains the jumps and where to find trends within one flight condition.
    expect(screen.getByText(/This engine flies in 6 flight conditions/)).toBeTruthy();
    // Both selectors are reachable by their labels.
    expect([screen.getByLabelText('Sensor Metric').tagName, screen.getByLabelText('Time Window').tagName]).toEqual(['SELECT', 'SELECT']);
  });

  // An engine that always flies in one flight condition keeps its 5-cycle trend.
  it('keeps the 5-cycle trend for an engine with one flight condition', async () => {
    // No readings are needed for the trend box.
    mocked.telemetry.mockResolvedValue([]);
    // The sample engine is an FD001 engine: one flight condition.
    show(engine());
    // Open the Sensor Telemetry tab.
    fireEvent.click(await screen.findByRole('button', { name: 'Sensor Telemetry' }));
    // The trend box shows a percentage.
    expect(await screen.findByText(/\+0\.0%/)).toBeTruthy();
    // And no "not comparable" note.
    expect(screen.queryByText('Not comparable')).toBeNull();
  });

  // The data receipt and the latest successful assessment are shown separately, and new unassessed data is flagged.
  it('keeps data receipt and the latest successful assessment apart and flags unassessed new data', async () => {
    // An outdated engine: its newest data (Batch B-015) is newer than its analysis (Batch B-014).
    show(engine({
      // An engine that is outdated: its newest data (batch B-015) is newer than its assessment.
      assessment: 'outdated', latestData: { batchId: 'B-015', receivedAt: '2026-11-27T09:00:00+00:00' },
      // The assessment built from batch B-014.
      analysis: analysis({ batchId: 'B-014' }),
    }));
    // The warning that new data is not yet assessed appears.
    expect(await screen.findByText('New data not yet assessed')).toBeTruthy();
    // The notice offers the engineer what an engineer can do (batches belong to supervisors).
    expect(screen.getByText(/Re-run the analysis to assess the new data\./)).toBeTruthy();
    // It does not ask the engineer to retry the batch.
    expect(screen.queryByText(/Retry the batch/)).toBeNull();
    // The receipt line names Batch B-015.
    expect(screen.getByText('Latest data received:').nextElementSibling?.textContent).toContain('Batch B-015');
    // The analysis line names data up to Batch B-014.
    expect(screen.getByText('Latest successful analysis:').nextElementSibling?.textContent).toContain('data up to Batch B-014');
    // The explanation says which batch brought the new data.
    expect(screen.getByText(/New data arrived in Batch B-015/)).toBeTruthy();
  });

  // Re-running the analysis is optional and, if it fails, the previous assessment stays and the failure is reported.
  it('presents re-running as optional and keeps the previous assessment when it fails', async () => {
    // The re-run request fails with an error.
    mocked.analyze.mockRejectedValue(new Error('The AI engine could not analyse this sensor data.'));
    // A current engine.
    show(engine());
    // The current status appears.
    expect(await screen.findByText('Assessment current')).toBeTruthy();
    // Find the re-run button.
    const rerun = screen.getByRole('button', { name: /Re-run analysis/ });
    // Its tooltip says the action is optional.
    expect(rerun.getAttribute('title')).toMatch(/Optional/);
    // Click it.
    fireEvent.click(rerun);
    // The message says the previous assessment is unchanged.
    expect(await screen.findByText(/The previous assessment and all records are unchanged/)).toBeTruthy();
    // The previous risk level still shows.
    expect(screen.getAllByText('High').length).toBeGreaterThan(0);
    // No success message appears.
    expect(screen.queryByText(/Analysis complete/)).toBeNull();
  });

  // An engine with too few cycles has no assessment, and the page says how many cycles it needs.
  it('explains why an engine with too few cycles has no assessment', async () => {
    // An engine with 3 cycles and no analysis.
    mocked.engine.mockResolvedValue({ engine: engine({ analysis: null, assessment: 'none', currentCycle: 3 }), recordedCycles: 3, analysisCount: 0, maintenanceCount: 0 });
    // Draw the page.
    render(<EngineDetailsPage engineId="FD001_1" role="engineer" onBack={vi.fn()} onChanged={vi.fn()} />);
    // The explanation names 3 cycles and the minimum of 5.
    expect(await screen.findByText(/It has 3 recorded cycles; an assessment needs at least 5/)).toBeTruthy();
  });

  // Administrators can download the report but cannot run the analysis.
  it('does not offer administrators an analysis action', async () => {
    // Draw the page as an administrator.
    show(engine(), 'admin');
    // The current status appears.
    expect(await screen.findByText('Assessment current')).toBeTruthy();
    // There is no re-run button.
    expect(screen.queryByRole('button', { name: /Re-run analysis/ })).toBeNull();
    // The report download is offered.
    expect(screen.getByRole('button', { name: /Download Report/ })).toBeTruthy();
  });

  // With the language model on, it rewrites the built-in wording once, showing only a brief neutral notice meanwhile.
  it('has the language model rewrite the built-in wording once, with only a brief neutral notice', async () => {
    // Turn the language model on.
    mocked.meta.mockResolvedValue({ ...meta, languageModelExplanations: true });
    // Hold the rewrite request open until the test finishes it.
    let finish: (rewritten: Analysis) => void = () => undefined;
    // The rewrite request returns a promise that the test resolves by hand.
    mocked.explainAnalysis.mockReturnValue(new Promise(resolve => { finish = resolve; }));
    // Draw the page.
    show(engine());
    // The brief notice appears while the rewrite is pending.
    expect(await screen.findByText('Updating the explanation…')).toBeTruthy();
    // Finish the rewrite with new wording.
    finish(analysis({ summary: 'Rewritten summary.', explanationSource: 'groq' }));
    // The rewritten text is shown.
    expect(await screen.findByText('Rewritten summary.')).toBeTruthy();
    // The notice is removed.
    expect(screen.queryByText('Updating the explanation…')).toBeNull();
    // The rewrite was requested exactly once.
    expect(mocked.explainAnalysis).toHaveBeenCalledOnce();
    // It was requested for this engine and analysis.
    expect(mocked.explainAnalysis).toHaveBeenCalledWith('FD001_1', 'a1');
    // No technical mention of the model appears on the page.
    expect(screen.queryAllByText(/Groq|language model/)).toHaveLength(0);
  });

  // When the language model fails, the built-in wording stays and no error is shown to the user.
  it('keeps the built-in wording quietly when the language model is unavailable', async () => {
    // Turn the language model on.
    mocked.meta.mockResolvedValue({ ...meta, languageModelExplanations: true });
    // The rewrite request fails.
    mocked.explainAnalysis.mockRejectedValue(new Error('The language model could not write this explanation right now.'));
    // Draw the page.
    show(engine());
    // The rewrite was attempted once.
    await waitFor(() => expect(mocked.explainAnalysis).toHaveBeenCalledOnce());
    // The notice goes away.
    await waitFor(() => expect(screen.queryByText('Updating the explanation…')).toBeNull());
    // The built-in summary is still shown.
    expect(screen.getByText('FD001_1 is rated High risk.')).toBeTruthy();
    // The error text is not shown to the user.
    expect(screen.queryByText(/could not write/)).toBeNull();
  });

  // The assessment appears once; technical method notes and disclaimers are not shown on the page.
  it('shows the assessment once and no AI method notes or disclaimers', async () => {
    // Draw the page with the language model off.
    show(engine());
    // The built-in summary appears.
    expect(await screen.findByText('FD001_1 is rated High risk.')).toBeTruthy();
    // The rewrite was not requested.
    expect(mocked.explainAnalysis).not.toHaveBeenCalled(); // no language model configured
    // Open the AI Analysis tab.
    fireEvent.click(screen.getByRole('button', { name: 'AI Analysis' }));
    // The summary is no longer shown on that tab.
    expect(screen.queryByText('FD001_1 is rated High risk.')).toBeNull();
    // No method notes or disclaimer text appears.
    expect(screen.queryAllByText(/SHAP|language model|decision-support system/)).toHaveLength(0);
  });
});
