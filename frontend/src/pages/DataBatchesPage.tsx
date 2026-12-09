// The Data Batches page (supervisors upload; administrators read it only).
//   * The upload card, and the live progress of the batch just uploaded (hooks/useBatchDetail.ts polls every second).
//   * The batch history table with paging; clicking a batch opens BatchDetails.
//   * When a watched batch finishes, onFleetChanged() refreshes notifications and fleet data elsewhere in the app.
//   * Retry re-analyses the engines that failed (POST /api/batches/<id>/retry).

// The React tools: stable callbacks, effects, and state.
import { useCallback, useEffect, useState } from 'react';
// The API functions, the loaders and the batch watcher hook.
import { api } from '../api/endpoints';
// The hook that loads data and tracks loading and errors.
import { useAsync } from '../hooks/useAsync';
// The hook that loads the open batch's details and keeps them fresh.
import { useBatchDetail } from '../hooks/useBatchDetail';
// The helper that says whether a batch is still processing, and the role type.
import { isBatchActive } from '../lib/batches';
// The role type: supervisor or administrator.
import type { Role } from '../types';
// The page's parts: the upload form, the progress panel, the history table and the details dialog.
import BatchUploadCard from '../components/batches/BatchUploadCard';
// The progress panel for the batch being tracked.
import BatchProgress from '../components/batches/BatchProgress';
// The table of all batches.
import BatchHistoryTable from '../components/batches/BatchHistoryTable';
// The details panel for the batch that is open.
import BatchDetails from '../components/batches/BatchDetails';
// The error and loading boxes.
import { ErrorBlock, LoadingBlock } from '../components/AsyncState';

// The inputs: the role, an optional batch to open, and the callbacks for engines and changes.
interface Props {
  role: Role; // who is using the page
  initialBatchId?: string | null; // open this batch's details, for example from a notification
  onSelectEngine: (engineId: string) => void; // opens an engine's page
  onFleetChanged: () => void; // a batch finished: new assessments and alerts exist
}

// How many batches are listed per page of the history.
const PAGE_SIZE = 20;

// Supervisors upload batches here and follow their processing; administrators can review every batch record.
export default function DataBatchesPage({ role, initialBatchId = null, onSelectEngine, onFleetChanged }: Props) {
  // Only supervisors may upload.
  const canUpload = role === 'supervisor';
  // The upload rules from the server, loaded once.
  const meta = useAsync(api.meta);
  // The history page shown (zero-based).
  const [page, setPage] = useState(0);
  // The batch history for that page; reloaded when the page changes.
  const history = useAsync(() => api.batches(page + 1, PAGE_SIZE), [page]);
  // The batch whose progress is being followed, or null.
  const [trackedId, setTrackedId] = useState<string | null>(null);
  // True while a file is being sent.
  const [uploading, setUploading] = useState(false);
  // The batch whose details dialog is open, or null.
  const [openId, setOpenId] = useState<string | null>(initialBatchId);
  // True while a retry is being requested.
  const [retrying, setRetrying] = useState(false);
  // The message of a failed retry, or null.
  const [retryError, setRetryError] = useState<string | null>(null);

  // A short name for the history reload function.
  const reloadHistory = history.reload;
  // Called when a watched batch finishes: refresh the history and tell the rest of the app.
  const finished = useCallback(() => { reloadHistory(); onFleetChanged(); }, [reloadHistory, onFleetChanged]);
  // Watch the tracked batch (the progress panel) and the opened batch (the details dialog).
  const tracked = useBatchDetail(trackedId, finished);
  // Load the details of the batch that is open.
  const opened = useBatchDetail(openId, finished);

  // A batch still processing (uploaded earlier, or in another tab) is followed as soon as the page opens.
  // The newest batch in the history, if any.
  const newest = history.data?.batches[0];
  // On the first page, follow the newest batch when it is still active and nothing is tracked yet.
  useEffect(() => {
    // Track the newest active batch on the first page, so its progress is followed.
    if (page === 0 && newest && isBatchActive(newest.status)) setTrackedId(current => current ?? newest.id);
  // Re-run when the page or the newest batch changes.
  }, [page, newest]);

  // The id of the batch that is being processed right now, or null.
  const processing = tracked.detail && isBatchActive(tracked.detail.batch.status) ? tracked.detail.batch.id
    // The batch whose progress is shown: the one tracked, or else the newest active one.
    : newest && isBatchActive(newest.status) ? newest.id : null;

  // Called after an upload succeeds: follow the new batch and show the first page.
  const uploaded = (batchId: string) => {
    // Follow the new batch.
    setTrackedId(batchId);
    // Go back to the first page of the history.
    setPage(0);
    // Reload the history so the new batch appears.
    reloadHistory();
  };

  // Retries the failed engines of a batch and follows its progress.
  const retry = async (batchId: string) => {
    // Show the retry as running and clear any old error.
    setRetrying(true);
    // Clear any earlier retry error.
    setRetryError(null);
    // The request may fail, so it is inside a try block.
    try {
      // Ask the server to retry the failed engines.
      await api.retryBatch(batchId);
      // Follow the batch again.
      setTrackedId(batchId);
      // Reload the progress and the details of the batch.
      tracked.reload();
      // Reload the open batch's details after a retry.
      opened.reload();
      // Reload the history.
      reloadHistory();
    // If the retry fails, catch the error and show it.
    } catch (err) {
      // Show why the retry could not start.
      setRetryError(err instanceof Error ? err.message : 'The retry could not be started.');
    // Whatever happens, the retry marker is cleared.
    } finally {
      // The retry is no longer running.
      setRetrying(false);
    }
  };

  // The page: heading, upload card, progress panel, history table, and the details dialog.
  return (
    // The page container with spacing between its parts.
    <div className="p-6 space-y-5">
      {/* The heading and the explanation, which differs by role. */}
      <div>
        {/* The page heading. */}
        <h2 className="text-sm font-semibold text-slate-800">Data Batches</h2>
        {/* The page description. */}
        <p className="text-xs text-slate-500 mt-0.5">
          {/* The description text, which depends on the role. */}
          {canUpload
            // The text for a supervisor: explains the upload.
            ? 'Upload engine sensor data exported from the airline\'s systems. Each upload is validated, stored and assessed automatically.'
            // The text for an administrator: explains that uploads are only reviewed.
            : 'Every sensor-data upload, including files that failed validation, and what happened to each engine.'}
        {/* End of the description. */}
        </p>
      {/* End of the heading block. */}
      </div>

      {/* The upload card, for supervisors only; it waits for the upload rules to load. */}
      {canUpload && (meta.data ? (
        // The upload card, shown when the form can be loaded.
        <BatchUploadCard
          // The schema of the upload form from the server.
          schema={meta.data.batchUpload}
          // The data dictionary the form explains: the flight-condition columns and the sensor columns.
          operatingSettings={meta.data.operatingSettings}
          // The sensor columns, with their names and units.
          sensors={meta.data.sensors}
          // Why uploads are disabled, when another batch is still processing.
          disabledReason={processing ? `Batch ${processing} is still being processed. Upload the next file when it has finished.` : null}
          // Tell the page whether an upload is running.
          onUploading={setUploading}
          // Track the new batch once it is uploaded.
          onUploaded={batch => uploaded(batch.id)}
        // End of the upload card's attributes.
        />
      // Otherwise show the error box or a loading message.
      ) : meta.error ? <ErrorBlock message={meta.error} onRetry={meta.reload} /> : <LoadingBlock label="Loading the upload form…" />)}

      {/* The progress panel, shown while a file is sent or a batch is followed. */}
      {(uploading || trackedId) && (
        // The progress panel for the batch being tracked.
        <BatchProgress
          // The batch to show, or none while a file is being sent.
          batch={uploading ? null : tracked.detail?.batch ?? null}
          // Whether a file is being sent.
          uploading={uploading}
          // Open the details of the tracked batch, when there is one.
          onViewDetails={trackedId ? () => setOpenId(trackedId) : undefined}
          // Retry the tracked batch, for supervisors only.
          onRetry={canUpload && trackedId ? () => void retry(trackedId) : undefined}
          // Whether a retry is running.
          retrying={retrying}
        // End of the progress panel's attributes.
        />
      )}
      {/* A retry error is shown here when no details dialog is open to show it. */}
      {retryError && !openId && <p className="text-xs text-red-600">{retryError}</p>}

      {/* The history table: a loading message, an error, or the table itself. */}
      {history.loading && !history.data ? <LoadingBlock label="Loading batch history…" />
        // If the history failed to load, show the error box.
        : history.error && !history.data ? <ErrorBlock message={history.error} onRetry={history.reload} />
          // Otherwise show the table.
          : (
            // The batch history table.
            <BatchHistoryTable
              // The batches on this page.
              batches={history.data?.batches ?? []}
              // The total number of batches.
              total={history.data?.total ?? 0}
              // The page number shown.
              page={page}
              // The number of batches on each page.
              pageSize={PAGE_SIZE}
              // Change the page when the pager is used.
              onPage={setPage}
              // Open a batch when its row is clicked.
              onOpen={setOpenId}
              // Only supervisors are offered a retry.
              canRetry={canUpload}
            // End of the table's attributes.
            />
          )}

      {/* The details dialog, shown when a batch is opened and loaded. */}
      {openId && opened.detail && (
        // The details panel for the batch that is open.
        <BatchDetails
          // The batch details to show.
          detail={opened.detail}
          // Only supervisors can retry a batch.
          canRetry={canUpload}
          // Whether a retry is running.
          retrying={retrying}
          // The error from a failed retry.
          retryError={retryError}
          // Retry the open batch.
          onRetry={() => void retry(openId)}
          // Select an engine to open its page.
          onSelectEngine={onSelectEngine}
          // Open another batch from a duplicate link.
          onOpenBatch={setOpenId}
          // Close the details panel.
          onClose={() => setOpenId(null)}
        // End of the details panel's attributes.
        />
      )}
      {/* An error loading the opened batch, with a button that closes the dialog. */}
      {openId && opened.error && !opened.detail && <ErrorBlock message={opened.error} onRetry={() => setOpenId(null)} />}
    {/* End of the page. */}
    </div>
  );
}
