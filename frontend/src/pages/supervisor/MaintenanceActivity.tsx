// Supervisors' view of maintenance across the fleet: coverage totals and the latest records with each engine's current risk
// (GET /api/maintenance/summary and /api/maintenance/recent).

// The API functions, the data-loading hook, the date formatter, the risk badge, and the loading and error boxes.
import { api } from '../../api/endpoints';
// The hook that loads the activity summary and the recent records.
import { useAsync } from '../../hooks/useAsync';
// The date formatter.
import { formatDate } from '../../lib/format';
// The risk badge for each engine.
import RiskBadge from '../../components/RiskBadge';
// The error and loading boxes.
import { ErrorBlock, LoadingBlock } from '../../components/AsyncState';

// This supervisor view lists the most recent maintenance actions logged across the whole fleet.
export default function MaintenanceActivity({ onSelectEngine }: { onSelectEngine: (id: string) => void }) {
  // The coverage totals, loaded once.
  const summary = useAsync(api.maintenanceSummary);
  // The latest records, loaded once.
  const recent = useAsync(api.recentMaintenance);

  // While either part loads for the first time, show a loading message.
  if ((summary.loading && !summary.data) || (recent.loading && !recent.data)) return <LoadingBlock label="Loading maintenance activity…" />;
  // The first error of the two, if any.
  const failure = summary.error ?? recent.error;
  // A failure, or missing data, shows the error; the retry button reloads both parts.
  if (failure || !summary.data || !recent.data) {
    // Show an error box whose retry reloads both sources.
    return <ErrorBlock message={failure ?? 'Maintenance activity is unavailable.'} onRetry={() => { summary.reload(); recent.reload(); }} />;
  }
  // The loaded records, under a short name.
  const recentRecords = recent.data;

  // The page: a heading, three totals, and the table of recent actions.
  return (
    // The page container with spacing between its parts.
    <div className="p-6 space-y-5">
      {/* The page heading. */}
      <div>
        {/* The section heading. */}
        <h2 className="text-sm font-semibold text-slate-800">Maintenance Activity</h2>
        {/* The section description. */}
        <p className="text-xs text-slate-500 mt-0.5">Recent maintenance actions across the monitored fleet.</p>
      {/* End of the heading block. */}
      </div>

      {/* The three coverage totals, side by side. */}
      <div className="grid grid-cols-3 gap-4">
        {/* The three totals, each with its label. */}
        {[
          // The figure: engines with maintenance records.
          { label: 'Engines with Maintenance Records', value: summary.data.enginesWithRecords },
          // The figure: engines with no records.
          { label: 'Engines with No Records', value: summary.data.enginesWithoutRecords },
          // The figure: total maintenance events.
          { label: 'Total Maintenance Events', value: summary.data.totalEvents },
        // Map the figures to the summary cards below.
        ].map(m => (
          // One total card.
          <div key={m.label} className="bg-white border border-slate-200 rounded-lg p-4">
            {/* The number. */}
            <p className="font-mono text-2xl font-bold text-slate-900">{m.value}</p>
            {/* Its label. */}
            <p className="text-xs text-slate-500 mt-1">{m.label}</p>
          {/* End of one summary card. */}
          </div>
        ))}
      {/* End of the summary row. */}
      </div>
      {/* The box with the table of recent actions. */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        {/* The box heading. */}
        <div className="px-4 py-3 border-b border-slate-100">
          {/* The table heading. */}
          <h3 className="text-xs font-semibold text-slate-700 uppercase tracking-wide">Recent Maintenance Actions</h3>
        {/* End of the heading block. */}
        </div>
        {/* The empty message, or the table. */}
        {recentRecords.length === 0 ? (
          // The message shown when there are no records.
          <div className="py-10 text-center text-sm text-slate-500">No maintenance records found.</div>
        // Otherwise show the table.
        ) : (
          // The table of recent maintenance actions.
          <table className="w-full text-sm">
            {/* The column headings. */}
            <thead>
              {/* The header row. */}
              <tr className="border-b border-slate-200 bg-slate-50">
                {/* One heading per column. */}
                {['Engine', 'Date', 'Action', 'Performed By', 'Notes'].map(h => (
                  // One column heading per name.
                  <th key={h} className="text-left px-4 py-2.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">{h}</th>
                ))}
              {/* End of the header row. */}
              </tr>
            {/* End of the table header. */}
            </thead>
            {/* One row per record; clicking a row opens the engine. */}
            <tbody className="divide-y divide-slate-100">
              {/* One table row for each recent record. */}
              {recentRecords.map(r => (
                // The row for one record.
                <tr key={r.id} className="hover:bg-slate-50 cursor-pointer" onClick={() => onSelectEngine(r.engineId)}>
                  {/* The engine id with its current risk. */}
                  <td className="px-4 py-3">
                    {/* The engine's identity and risk. */}
                    <div className="flex items-center gap-2">
                      {/* The engine identifier, as a button so keyboard users can open the engine (Tab, then Enter); its
                          click reaches the row's handler. */}
                      <button type="button" aria-label={`Open engine ${r.engineId}`} className="font-mono text-xs font-semibold text-slate-800 hover:underline rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500">{r.engineId}</button>
                      {/* The engine's current risk badge. */}
                      <RiskBadge risk={r.engineRisk} size="sm" />
                    {/* End of the engine block. */}
                    </div>
                  {/* End of the engine cell. */}
                  </td>
                  {/* The date of the work. */}
                  <td className="px-4 py-3 text-xs font-mono text-slate-600">{formatDate(r.date)}</td>
                  {/* The action taken. */}
                  <td className="px-4 py-3 text-xs text-slate-700">{r.action}</td>
                  {/* The engineer's name. */}
                  <td className="px-4 py-3 text-xs text-slate-600">{r.performedBy}</td>
                  {/* The notes, or a dash when there are none. */}
                  <td className="px-4 py-3 text-xs text-slate-500">{r.notes || '—'}</td>
                {/* End of the record row. */}
                </tr>
              ))}
            {/* End of the table body. */}
            </tbody>
          {/* End of the table. */}
          </table>
        )}
      {/* End of the table box. */}
      </div>
    {/* End of the page. */}
    </div>
  );
}
