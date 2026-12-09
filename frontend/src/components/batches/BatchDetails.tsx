// Everything about one batch: file facts, row and engine counts, validation problems (with row numbers), ignored columns,
// and the per-engine results table (status, risk, Health Score, RUL, error). Supervisors get a retry button when some
// engine analyses failed. Engine IDs link to the engine page.

// useState keeps the page number of the engine table.
import { useState } from 'react';
// The alert and retry icons, and the close icon.
import { AlertCircle, RotateCw, X } from 'lucide-react';
// The batch status and engine outcome labels and tones, and the check for a batch still in progress.
import { BATCH_STATUS_LABELS, BATCH_STATUS_TONES, ENGINE_RESULT_LABELS, ENGINE_RESULT_TONES, isBatchActive } from '../../lib/batches';
// The file-size and date formatters for the batch details.
import { formatBytes, formatTimestamp } from '../../lib/format';
// The BatchDetail type, the pager, the risk and status badges, and the progress panel.
import type { BatchDetail } from '../../types';
// The page controls for the engine table.
import Pager from '../Pager';
// The risk badge for each engine's assessment.
import RiskBadge from '../RiskBadge';
// The status badge for each engine's result.
import StatusBadge from '../StatusBadge';
// The live progress panel shown at the top.
import BatchProgress from './BatchProgress';
// The shared accessible dialog: named for screen readers, focus kept inside, Escape closes it.
import Modal from '../Modal';

// The inputs: the batch detail, retry state, and the actions for engines, batches and closing.
interface Props {
  detail: BatchDetail; // the batch with its engine results
  canRetry: boolean; // true when the user may retry (supervisors)
  retrying: boolean; // true while a retry is being requested
  retryError: string | null; // the message of a failed retry, or null
  onRetry: () => void; // starts the retry
  onSelectEngine: (engineId: string) => void; // opens an engine's page
  onOpenBatch: (batchId: string) => void; // opens another batch (the one it repeats)
  onClose: () => void; // closes the details
}

// How many engine rows are shown on one page of the table.
const ENGINE_PAGE = 25;

// One labelled figure in the grid of facts.
function Fact({ label, value }: { label: string; value: string | number }) {
  // The label above, and the value below in monospace; numbers get thousands separators.
  return (
    // The outer box of the batch details.
    <div>
      {/* The caption. */}
      <p className="text-[10px] text-slate-400 uppercase tracking-wide">{label}</p>
      {/* The value: numbers are formatted in British style. */}
      <p className="text-sm text-slate-800 font-medium font-mono mt-0.5">{typeof value === 'number' ? value.toLocaleString('en-GB') : value}</p>
    {/* End of the batch details box. */}
    </div>
  );
}

/** Everything that happened to one batch, down to each engine. */
export default function BatchDetails({ detail, canRetry, retrying, retryError, onRetry, onSelectEngine, onOpenBatch, onClose }: Props) {
  // Split the detail into the batch and its engine results.
  const { batch, engines } = detail;
  // The page of the engine table being shown; starts at the first page.
  const [page, setPage] = useState(0);
  // True while the batch is still being processed.
  const active = isBatchActive(batch.status);
  // The engine rows for the current page.
  const visible = engines.slice(page * ENGINE_PAGE, (page + 1) * ENGINE_PAGE);

  // The dialog: a dark backdrop with a white panel on top.
  return (
    // The dialog, named for screen readers: the white panel over a dark backdrop (Escape or the backdrop closes it).
    <Modal label={`Batch ${batch.id}`} onClose={onClose} layer="flex items-start justify-center p-4 overflow-auto"
           // The backdrop's colour, and the panel's size and look.
           backdrop="absolute inset-0 bg-black/30" panel="relative bg-white rounded-lg shadow-2xl w-full max-w-5xl my-6">
      {/* The sticky header with the batch id, status, file name and close button. */}
      <div className="sticky top-0 z-10 bg-white border-b border-slate-200 px-6 py-4 flex items-start justify-between gap-3 rounded-t-lg">
        {/* The id and status on one line, the file details below. */}
        <div className="min-w-0">
          {/* The batch id and its status badge. */}
          <div className="flex items-center gap-3">
            {/* The batch identifier as the heading. */}
            <h2 className="font-mono font-bold text-lg text-slate-900">{batch.id}</h2>
            {/* The status badge: its label, colour and whether it is live. */}
            <StatusBadge label={BATCH_STATUS_LABELS[batch.status]} tone={BATCH_STATUS_TONES[batch.status]} live={active} />
          {/* End of the heading row. */}
          </div>
          {/* The file name, size and uploader. */}
          <p className="text-xs text-slate-500 mt-0.5 break-all">{batch.filename} · {formatBytes(batch.fileSize)} · uploaded by {batch.uploadedBy}</p>
        {/* End of the summary block. */}
        </div>
        {/* The close button. */}
        <button onClick={onClose} className="p-1.5 rounded hover:bg-slate-100 text-slate-500" aria-label="Close batch details"><X size={16} /></button>
      {/* End of the details panel. */}
      </div>

      {/* The body of the dialog. */}
      <div className="px-6 py-5 space-y-5">
        {/* The processing progress; the retry button appears when allowed. */}
        <BatchProgress batch={batch} onRetry={canRetry ? onRetry : undefined} retrying={retrying} />
        {/* The retry error, if the last retry failed. */}
        {retryError && <p className="text-xs text-red-600">{retryError}</p>}

        {/* The timing facts: when it was received, started, imported and completed. */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 bg-slate-50 rounded-lg p-4">
          {/* When the upload arrived. */}
          <Fact label="Received" value={formatTimestamp(batch.receivedAt)} />
          {/* When processing started. */}
          <Fact label="Processing started" value={formatTimestamp(batch.processingStartedAt)} />
          {/* When the rows were stored, or that they were not. */}
          <Fact label="Observations stored" value={formatTimestamp(batch.importedAt, 'Not imported')} />
          {/* When it finished, or that it is still in progress. */}
          <Fact label="Completed" value={formatTimestamp(batch.completedAt, active ? 'In progress' : '—')} />
        {/* End of the counts section. */}
        </div>

        {/* The row and engine counts. */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-4">
          {/* Rows in the file. */}
          <Fact label="Rows received" value={batch.totalRows} />
          {/* Rows that passed the checks. */}
          <Fact label="Valid rows" value={batch.validRows} />
          {/* Rows that failed the checks. */}
          <Fact label="Rejected rows" value={batch.rejectedRows} />
          {/* Rows saved as new observations. */}
          <Fact label="Imported" value={batch.importedRows} />
          {/* Rows already stored and skipped. */}
          <Fact label="Already stored" value={batch.duplicateRows} />
          {/* Engines in the file. */}
          <Fact label="Engines in file" value={batch.totalEngines} />
          {/* Engines seen for the first time. */}
          <Fact label="New engines" value={batch.newEngines} />
          {/* Existing engines that received new data. */}
          <Fact label="Existing engines updated" value={batch.updatedEngines} />
          {/* Engines whose analysis succeeded. */}
          <Fact label="Analyses succeeded" value={batch.analyzedEngines} />
          {/* Engines whose analysis failed. */}
          <Fact label="Analyses failed" value={batch.failedEngines} />
        {/* End of the file details section. */}
        </div>

        {/* The columns that were skipped, shown only when there are some. */}
        {batch.ignoredColumns && batch.ignoredColumns.length > 0 && (
          // The list of columns the system ignored.
          <p className="text-xs text-slate-500">Ignored columns (not used by AeroGuard): <span className="font-mono">{batch.ignoredColumns.join(', ')}</span></p>
        )}

        {/* The validation problems, shown only when the file had some. */}
        {(batch.issues?.length ?? 0) > 0 && (
          // The red panel listing the problems.
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 space-y-2">
            {/* The panel heading with its icon. */}
            <p className="text-xs font-semibold text-red-800 uppercase tracking-wide flex items-center gap-1.5">
              {/* The validation result heading: the file was not imported. */}
              <AlertCircle size={13} /> Validation result: the file was not imported
            {/* End of the validation heading. */}
            </p>
            {/* One bullet per problem message. */}
            <ul className="space-y-1 list-disc pl-5">
              {/* One list item for each validation problem. */}
              {batch.issues!.map((issue, i) => <li key={i} className="text-xs text-red-800">{issue.message}</li>)}
            {/* End of the problem list. */}
            </ul>
            {/* A link to the earlier batch this file repeats, when there is one. */}
            {batch.duplicateOf && (
              // A link to the batch that this file duplicates, when one exists.
              <button onClick={() => onOpenBatch(batch.duplicateOf!)} className="text-xs font-medium text-red-800 underline">
                {/* The link text with the batch identifier. */}
                Open batch {batch.duplicateOf}
              {/* End of the duplicate link. */}
              </button>
            )}
          {/* End of the validation box. */}
          </div>
        )}

        {/* The per-engine table, shown only when the batch has engines. */}
        {engines.length > 0 && (
          // The bordered box around the table and its pager.
          <div className="border border-slate-200 rounded-lg overflow-hidden">
            {/* The table heading. */}
            <div className="px-4 py-3 border-b border-slate-100">
              {/* The heading above the engine table. */}
              <p className="text-xs font-semibold text-slate-700 uppercase tracking-wide">Engines in this batch</p>
            {/* End of the heading area. */}
            </div>
            {/* The table itself, scrollable sideways on small screens. */}
            <div className="overflow-x-auto">
              {/* The engine table. */}
              <table className="w-full text-sm">
                {/* The column headings. */}
                <thead>
                  {/* The header row of the engine table. */}
                  <tr className="border-b border-slate-200 bg-slate-50">
                    {/* One heading per column. */}
                    {['Engine', 'New readings', 'Cycles', 'Outcome', 'Assessment'].map(h => (
                      // One column heading for each name in the list.
                      <th key={h} className="text-left px-4 py-2 text-xs font-semibold text-slate-500 uppercase tracking-wide">{h}</th>
                    ))}
                  {/* End of the header row. */}
                  </tr>
                {/* End of the table header. */}
                </thead>
                {/* The rows of the current page. */}
                <tbody className="divide-y divide-slate-100">
                  {/* One table row for each engine shown on this page. */}
                  {visible.map(e => (
                    // One row per engine.
                    <tr key={e.engineId} className="align-top">
                      {/* The engine id (a link) and a "New" tag for new engines. */}
                      <td className="px-4 py-2.5">
                        {/* The engine identifier, a link that opens its page. */}
                        <button onClick={() => onSelectEngine(e.engineId)} className="font-mono text-xs font-semibold text-blue-700 hover:underline">{e.engineId}</button>
                        {/* A badge marking an engine that is new in this batch. */}
                        {e.isNewEngine && <span className="ml-2 text-[10px] uppercase tracking-wide text-slate-500 border border-slate-200 rounded px-1">New</span>}
                      {/* End of the engine cell. */}
                      </td>
                      {/* The number of new readings, plus the number already stored. */}
                      <td className="px-4 py-2.5 text-xs font-mono text-slate-700">
                        {/* The new and duplicate reading counts for the engine. */}
                        {e.newReadings}{e.duplicateReadings > 0 && <span className="text-slate-400"> (+{e.duplicateReadings} already stored)</span>}
                      {/* End of the readings cell. */}
                      </td>
                      {/* The first and last new cycle, or a dash. */}
                      <td className="px-4 py-2.5 text-xs font-mono text-slate-600">{e.firstCycle !== null ? `${e.firstCycle}–${e.lastCycle}` : '—'}</td>
                      {/* The outcome badge, and the error text when there is one. */}
                      <td className="px-4 py-2.5">
                        {/* The result status of this engine. */}
                        <StatusBadge label={ENGINE_RESULT_LABELS[e.status]} tone={ENGINE_RESULT_TONES[e.status]} live={e.status === 'pending' && active} />
                        {/* The error message for a failed engine. */}
                        {e.error && <p className="text-[11px] text-slate-500 mt-1 max-w-xs">{e.error}</p>}
                      {/* End of the result cell. */}
                      </td>
                      {/* The risk badge with the Health Score and RUL, or a dash when there is no assessment. */}
                      <td className="px-4 py-2.5 text-xs text-slate-600">
                        {/* When the engine has an assessment, show its risk and health; otherwise show a dash. */}
                        {e.risk ? (
                          // The risk badge next to the two numbers.
                          <span className="flex items-center gap-2">
                            {/* The risk badge of the engine's assessment. */}
                            <RiskBadge risk={e.risk} size="sm" />
                            {/* The health score and remaining life. */}
                            <span className="font-mono">Health {Math.round(e.healthScore ?? 0)} · RUL {Math.round(e.rul ?? 0)}</span>
                          {/* End of the risk and health block. */}
                          </span>
                        // The dash shown when there is no assessment.
                        ) : '—'}
                      {/* End of the assessment cell. */}
                      </td>
                    {/* End of the engine row. */}
                    </tr>
                  ))}
                {/* End of the table body. */}
                </tbody>
              {/* End of the table. */}
              </table>
            {/* End of the engine table box. */}
            </div>
            {/* The page controls under the table. */}
            <Pager page={page} total={engines.length} pageSize={ENGINE_PAGE} onPage={setPage} />
          {/* End of the engine section. */}
          </div>
        )}

        {/* A note about what a retry does, shown when a retry is possible. */}
        {canRetry && batch.failedEngines > 0 && !active && (
          // The explanation of what a retry does.
          <p className="text-xs text-slate-500 flex items-center gap-1.5">
            {/* The retry icon and the explanation sentence. */}
            <RotateCw size={12} /> Retrying re-analyses only the failed engines, using each engine's complete stored history.
            {/* The second sentence: previous assessments stay until a retry succeeds. */}
            Their previous successful assessments stay in place until a retry succeeds.
          {/* End of the retry note. */}
          </p>
        )}
      {/* End of the details body. */}
      </div>
    {/* End of the dialog. */}
    </Modal>
  );
}
