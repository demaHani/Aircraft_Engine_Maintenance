// Frontend test: the Data Batches page with a mocked api, checking role-specific controls and batch details.
// Run with npm test from the frontend folder; render draws the page in a fake browser and screen finds what a user sees.

// The test framework: describe groups tests, it is one test, expect checks a result, beforeEach runs before each test, vi replaces modules and functions with fakes.
import { beforeEach, describe, expect, it, vi } from 'vitest';
// The rendering helpers: fireEvent simulates clicks and typing, waitFor waits for a condition.
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
// The page under test.
import DataBatchesPage from './DataBatchesPage';
// The real API module, which the tests replace with fakes below.
import { api } from '../api/endpoints';
// Sample batch and reference data.
import { batch, meta } from '../test/fixtures';
// The batch type, used for typing the helper below.
import type { Batch } from '../types';

// Replace the real API module with fakes: each endpoint the page can call becomes a vi.fn().
vi.mock('../api/endpoints', () => ({
  // The fake batch functions the page can call.
  api: { meta: vi.fn(), batches: vi.fn(), batch: vi.fn(), uploadBatch: vi.fn(), retryBatch: vi.fn(), downloadTemplate: vi.fn() },
}));
// The typed view of the fake API, so each fake can be given its expected answer.
const mocked = vi.mocked(api);
// Builds the paged answer the batches list returns for a given list of batches.
const page = (batches: Batch[]) => ({ batches, total: batches.length, page: 1, pageSize: 20 });

// Draws the page for a role and returns the fake "fleet changed" callback so a test can check it.
function renderPage(role: 'supervisor' | 'admin' = 'supervisor', onFleetChanged = vi.fn()) {
  // Draw the page with the role and the fake callbacks.
  render(<DataBatchesPage role={role} onSelectEngine={vi.fn()} onFleetChanged={onFleetChanged} />);
  // Hand back the callback for checks.
  return onFleetChanged;
}

// Before each test: clear every fake, then give the reference data, an empty list and a successful template download.
beforeEach(() => {
  // Clear all fakes so one test cannot leak answers into the next.
  vi.resetAllMocks();
  // The page loads the reference data first.
  mocked.meta.mockResolvedValue(meta);
  // The batch list starts empty.
  mocked.batches.mockResolvedValue(page([]));
  // The template download succeeds.
  mocked.downloadTemplate.mockResolvedValue();
});

// The group of tests for the Data Batches page.
describe('DataBatchesPage', () => {
  // A supervisor sees the upload area, the template button and the required format.
  it('gives supervisors the upload area, the CSV template and the required format', async () => {
    // Draw the page as a supervisor.
    renderPage();
    // The upload heading appears.
    expect(await screen.findByText('Upload sensor data')).toBeTruthy();
    // The CSV note is shown.
    expect(screen.getByText(/CSV is the supported format/)).toBeTruthy();
    // The column requirement is shown.
    expect(screen.getByText('Required format (27 columns)')).toBeTruthy();
    // The format panel names each flight-condition column as the file writes it, with its meaning and unit.
    expect(screen.getByText('altitude')).toBeTruthy();
    // The readable name and unit of the altitude column.
    expect(screen.getByText('Altitude (thousand ft)')).toBeTruthy();
    // The sensor columns are listed too, with their units.
    expect(screen.getByText('Total temperature at HPC outlet (°R)')).toBeTruthy();
    // Click the template button.
    fireEvent.click(screen.getByRole('button', { name: /Download CSV template/ }));
    // The template download was requested once.
    expect(mocked.downloadTemplate).toHaveBeenCalledOnce();
    // With no batches, the empty message appears.
    expect(await screen.findByText('No batches yet')).toBeTruthy();
  });

  // A file that is not a CSV is refused before any upload is attempted.
  it('refuses a file that is not CSV before sending it', async () => {
    // Draw the page as a supervisor.
    renderPage();
    // Find the file chooser.
    const input = await screen.findByLabelText(/Choose a CSV file/);
    // Choose a spreadsheet file.
    fireEvent.change(input, { target: { files: [new File(['x'], 'fleet.xlsx')] } });
    // The refusal message appears.
    expect(await screen.findByText(/Only .csv files are accepted/)).toBeTruthy();
    // The upload button is disabled.
    expect((screen.getByRole('button', { name: /Validate and upload/ }) as HTMLButtonElement).disabled).toBe(true);
    // No upload request was sent.
    expect(mocked.uploadBatch).not.toHaveBeenCalled();
  });

  // A failed upload keeps the file and the button, so the same file can be sent again.
  it('lets the same file be sent again after a failed upload', async () => {
    // The first upload fails (another batch is still running); the second succeeds.
    mocked.uploadBatch.mockRejectedValueOnce(new Error('Batch B-001 is still being processed. Try again when it has finished.'))
      // The second attempt creates batch B-002.
      .mockResolvedValueOnce(batch({ id: 'B-002' }));
    // The page then follows the new batch.
    mocked.batch.mockResolvedValue({ batch: batch({ id: 'B-002' }), engines: [] });
    // Draw the page as a supervisor.
    renderPage();
    // Choose a CSV file.
    fireEvent.change(await screen.findByLabelText(/Choose a CSV file/), { target: { files: [new File(['subset,unit'], 'fleet.csv')] } });
    // The upload button.
    const upload = screen.getByRole('button', { name: /Validate and upload/ }) as HTMLButtonElement;
    // Send the file.
    fireEvent.click(upload);
    // The reason appears.
    expect(await screen.findByText(/still being processed/)).toBeTruthy();
    // The button stays available for the same file.
    expect(upload.disabled).toBe(false);
    // Send it again.
    fireEvent.click(upload);
    // The second attempt is made.
    await waitFor(() => expect(mocked.uploadBatch).toHaveBeenCalledTimes(2));
  });

  // The details show the validation problems of a rejected batch and the outcome of each engine.
  it('shows validation errors and per-engine outcomes in the batch details', async () => {
    // A rejected batch with one listed problem.
    const rejected = batch({
      // The rejected batch: nothing was imported and no engines were analysed.
      id: 'B-002', status: 'validation_failed', importedAt: null, importedRows: 0, analyzedEngines: 0,
      // The summary explaining why the file was not imported.
      errorSummary: 'The file was not imported.',
      // The one validation problem listed for the rejected batch.
      issues: [{ code: 'non_numeric', message: 'phi contains non-numeric data at row 48.', column: 'phi', rows: [48], count: 1 }],
    });
    // A partly analysed batch with one success and one failure.
    const partial = batch({ status: 'partially_analyzed', analyzedEngines: 1, failedEngines: 1 });
    // The list shows both batches.
    mocked.batches.mockResolvedValue(page([rejected, partial]));
    // Each batch's details: B-002 has no engine rows; B-001 has one analysed and one failed engine.
    mocked.batch.mockImplementation(async id => id === 'B-002' ? { batch: rejected, engines: [] } : {
      // The partly analysed batch shown in the details.
      batch: partial,
      // The engines of the partly analysed batch.
      engines: [
        // The first engine was analysed successfully.
        { engineId: 'FD001_1', isNewEngine: true, newReadings: 6, duplicateReadings: 0, firstCycle: 1, lastCycle: 6,
          // The first engine: analysed successfully with its risk and health.
          status: 'analyzed', analysisId: 'a1', risk: 'High', healthScore: 58, rul: 40, error: null, startedAt: null, completedAt: null },
        // The second engine failed with an error message.
        { engineId: 'FD001_2', isNewEngine: true, newReadings: 6, duplicateReadings: 0, firstCycle: 1, lastCycle: 6,
          // The second engine: analysis failed, so it has no risk or health values.
          status: 'failed', analysisId: null, risk: null, healthScore: null, rul: null,
          // The error message shown for the failed engine.
          error: 'The AI engine could not analyse this sensor data.', startedAt: null, completedAt: null },
      ],
    });
    // Draw the page.
    renderPage();

    // Open the rejected batch.
    fireEvent.click(await screen.findByText('B-002'));
    // Its validation problem is listed.
    expect(await screen.findByText('phi contains non-numeric data at row 48.')).toBeTruthy();
    // The details are a dialog named after the batch, for screen readers.
    expect(screen.getByRole('dialog', { name: 'Batch B-002' })).toBeTruthy();
    // Close the details.
    fireEvent.click(screen.getByRole('button', { name: 'Close batch details' }));

    // Open the partly analysed batch from the keyboard: its details button is named after the batch and offers the retry.
    fireEvent.click(await screen.findByRole('button', { name: 'Details / retry for batch B-001' }));
    // The failed engine is labelled.
    expect(await screen.findByText('Analysis failed')).toBeTruthy();
    // Its error message is shown.
    expect(screen.getByText('The AI engine could not analyse this sensor data.')).toBeTruthy();
    // The successful engine shows its health and remaining life.
    expect(screen.getByText('Health 58 · RUL 40')).toBeTruthy();
  });

  // A batch still being processed is polled until it completes, then the fleet is refreshed once.
  it('follows a batch that is still processing until it finishes', async () => {
    // A running batch: one of two engines done.
    const running = batch({ status: 'analyzing', completedAt: null, enginesToAnalyze: 2, analyzedEngines: 1 });
    // A finished batch: both engines done.
    const done = batch({ enginesToAnalyze: 2, analyzedEngines: 2 });
    // The first list answer is running; later answers are finished.
    mocked.batches.mockResolvedValueOnce(page([running])).mockResolvedValue(page([done]));
    // The same pattern for the batch details.
    mocked.batch.mockResolvedValueOnce({ batch: running, engines: [] }).mockResolvedValue({ batch: done, engines: [] });
    // Draw the page and keep the fleet-changed callback.
    const onFleetChanged = renderPage();
    // The running progress sentence appears.
    expect(await screen.findByText('1 of 2 engines analysed · 1 remaining')).toBeTruthy();
    // The fleet-changed callback fires exactly once when the batch completes.
    await waitFor(() => expect(onFleetChanged).toHaveBeenCalledOnce(), { timeout: 3000 });
    // The completed message appears.
    expect(await screen.findByText('Batch completed')).toBeTruthy();
  });

  // Administrators can see the batch list but get no upload area.
  it('lets administrators review batches without uploading', async () => {
    // The list has one batch.
    mocked.batches.mockResolvedValue(page([batch()]));
    // Draw the page as an administrator.
    renderPage('admin');
    // The batch appears in the list.
    expect(await screen.findByText('B-001')).toBeTruthy();
    // The upload heading is absent.
    expect(screen.queryByText('Upload sensor data')).toBeNull();
  });
});
