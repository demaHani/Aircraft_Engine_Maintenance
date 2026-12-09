// The paged table of all batches (newest first) on the Data Batches page. Clicking a row opens its details.

// The icons used for the empty state and the row's arrow.
import { ChevronRight, Inbox } from 'lucide-react';
// The status labels and tones, the activity check, and the date formatter.
import { BATCH_STATUS_LABELS, BATCH_STATUS_TONES, isBatchActive } from '../../lib/batches';
// The timestamp formatter for the table.
import { formatTimestamp } from '../../lib/format';
// The Batch type, the pager and the status badge.
import type { Batch } from '../../types';
// The page controls at the bottom of the table.
import Pager from '../Pager';
// The status label shown for each batch.
import StatusBadge from '../StatusBadge';

// The inputs: the batches on this page, the total count, the paging state, the open action, and whether the user may retry.
interface Props {
  batches: Batch[]; // the batches on the current page
  total: number; // how many batches exist in all
  page: number; // zero-based index of the page
  pageSize: number; // how many rows a page shows
  onPage: (page: number) => void; // asks for another page
  onOpen: (batchId: string) => void; // opens a batch's details
  canRetry: boolean; // true for supervisors, the only role that may retry failed analyses
}

// The column headings; the last one is blank for the "Details" arrow.
const COLUMNS = ['Batch ID', 'Filename', 'Received', 'Uploaded by', 'Engines', 'Readings', 'Analysed', 'Failed', 'Status', ''];

// The history table with its empty state and pager.
export default function BatchHistoryTable({ batches, total, page, pageSize, onPage, onOpen, canRetry }: Props) {
  // The text of a row's details button: "Details / retry" when some analyses failed and this user may retry them.
  const detailsLabel = (b: Batch) => (canRetry && b.failedEngines > 0 && !isBatchActive(b.status) ? 'Details / retry' : 'Details');
  // The box: a heading row with the count, then the table or the empty message, then the pager.
  return (
    // The section, labelled for screen readers.
    <section className="bg-white border border-slate-200 rounded-lg overflow-hidden" aria-label="Batch history">
      {/* The heading row with the number of batches. */}
      <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
        {/* The table heading: batch history. */}
        <h2 className="text-xs font-semibold text-slate-700 uppercase tracking-wide">Batch history</h2>
        {/* The number of batches, in singular or plural. */}
        <span className="text-xs text-slate-400">{total} {total === 1 ? 'batch' : 'batches'}</span>
      {/* End of the heading row. */}
      </div>
      {/* Show the empty message when there are no batches, otherwise the table. */}
      {batches.length === 0 ? (
        // The empty state: an icon and two lines of text.
        <div className="py-12 text-center">
          {/* The inbox icon shown in the empty state. */}
          <Inbox size={28} className="mx-auto text-slate-300" />
          {/* The empty-state heading: no batches yet. */}
          <p className="text-sm text-slate-500 font-medium mt-2">No batches yet</p>
          {/* The empty-state explanation. */}
          <p className="text-xs text-slate-400 mt-1">Uploaded files appear here, including files that fail validation.</p>
        {/* End of the empty-state box. */}
        </div>
      // When there are batches, the table is shown.
      ) : (
        // The table, scrollable sideways on small screens.
        <div className="overflow-x-auto">
          {/* The table of batches. */}
          <table className="w-full text-sm">
            {/* The column headings. */}
            <thead>
              {/* The header row of the table. */}
              <tr className="border-b border-slate-200 bg-slate-50">
                {/* One heading per column. */}
                {COLUMNS.map(h => (
                  // The column headers, one for each heading name.
                  <th key={h} className="text-left px-4 py-2.5 text-xs font-semibold text-slate-500 uppercase tracking-wide whitespace-nowrap">{h}</th>
                ))}
              {/* End of the header row. */}
              </tr>
            {/* End of the table header. */}
            </thead>
            {/* One row per batch; clicking a row opens it. */}
            <tbody className="divide-y divide-slate-100">
              {/* One table row for each batch on the page. */}
              {batches.map(b => (
                // The row; clicking it opens the batch.
                <tr key={b.id} onClick={() => onOpen(b.id)} className="hover:bg-slate-50 cursor-pointer group">
                  {/* The batch id. */}
                  <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-800">{b.id}</td>
                  {/* The file name, cut short with the full name as a tooltip. */}
                  <td className="px-4 py-3 text-xs text-slate-600 max-w-[14rem] truncate" title={b.filename}>{b.filename}</td>
                  {/* When the file was received. */}
                  <td className="px-4 py-3 text-xs font-mono text-slate-500 whitespace-nowrap">{formatTimestamp(b.receivedAt)}</td>
                  {/* Who uploaded it. */}
                  <td className="px-4 py-3 text-xs text-slate-600">{b.uploadedBy}</td>
                  {/* How many engines the file contains. */}
                  <td className="px-4 py-3 text-xs font-mono text-slate-700">{b.totalEngines}</td>
                  {/* How many readings were imported. */}
                  <td className="px-4 py-3 text-xs font-mono text-slate-700">{b.importedRows.toLocaleString('en-GB')}</td>
                  {/* How many engine analyses succeeded. */}
                  <td className="px-4 py-3 text-xs font-mono text-slate-700">{b.analyzedEngines}</td>
                  {/* How many engine analyses failed, in red when there are any. */}
                  <td className={`px-4 py-3 text-xs font-mono ${b.failedEngines ? 'text-red-600 font-semibold' : 'text-slate-700'}`}>{b.failedEngines}</td>
                  {/* The status badge, pulsing while the batch is still being processed. */}
                  <td className="px-4 py-3"><StatusBadge label={BATCH_STATUS_LABELS[b.status]} tone={BATCH_STATUS_TONES[b.status]} live={isBatchActive(b.status)} /></td>
                  {/* The "Details" link with an arrow; it says "Details / retry" when some analyses failed and the user may retry. */}
                  <td className="px-4 py-3 text-right whitespace-nowrap">
                    {/* The details button in the last column, so keyboard users can open the batch (Tab, then Enter); its
                        click reaches the row's handler. Its name says which batch it opens. */}
                    <button type="button" aria-label={`${detailsLabel(b)} for batch ${b.id}`}
                            // The button's text style and the keyboard focus ring.
                            className="text-xs font-medium text-blue-600 group-hover:text-blue-700 inline-flex items-center gap-1 rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500">
                      {/* The text: details, or details and retry when some analyses failed and the user may retry. */}
                      {detailsLabel(b)} <ChevronRight size={12} />
                    {/* End of the details button. */}
                    </button>
                  {/* End of the last cell. */}
                  </td>
                {/* End of the batch row. */}
                </tr>
              ))}
            {/* End of the table body. */}
            </tbody>
          {/* End of the table. */}
          </table>
        {/* End of the table box. */}
        </div>
      )}
      {/* The page controls under the table. */}
      <Pager page={page} total={total} pageSize={pageSize} onPage={onPage} />
    {/* End of the section. */}
    </section>
  );
}
