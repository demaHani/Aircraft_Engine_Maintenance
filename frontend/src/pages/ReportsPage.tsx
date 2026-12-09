// Lists the engines with the lowest Health Scores as report starting points, and the recently generated reports.
// Downloading builds the PDF on the server (GET /api/engines/<id>/report.pdf) and saves it in the browser.

// The React state hook.
import { useState } from 'react';
// The icons: download, document, and the spinner shown while a report is built.
import { Download, FileText, Loader2 } from 'lucide-react';
// The API functions, the data-loading hook, the formatters, and the shared display pieces.
import { api } from '../api/endpoints';
// The hook that loads the reports and the engine list.
import { useAsync } from '../hooks/useAsync';
// The name, file-size and date formatters.
import { datasetLabel, formatBytes, formatTimestamp } from '../lib/format';
// The risk badge for each engine.
import RiskBadge from '../components/RiskBadge';
// The error and loading boxes.
import { ErrorBlock, InlineError, LoadingBlock } from '../components/AsyncState';

// The input: a function that opens an engine's page.
interface Props {
  onSelectEngine: (id: string) => void; // opens the engine's details
}

// How many engines are offered as starting points.
const SHOWN = 8;

// The reports page component.
export default function ReportsPage({ onSelectEngine }: Props) {
  // The fleet list, loaded once.
  const fleet = useAsync(api.engines);
  // The list of recently generated reports, loaded once.
  const recent = useAsync(api.reports);
  // The engine whose report is being built, or null.
  const [busyId, setBusyId] = useState<string | null>(null);
  // The message of a failed download, or null.
  const [downloadError, setDownloadError] = useState<string | null>(null);

  // Engines with the lowest Health Score are the most useful report starting points.
  const notable = [...(fleet.data ?? [])]
    // Only engines that have an assessment can give a report.
    .filter(e => e.analysis !== null)
    // Sort from the lowest Health Score upwards.
    .sort((a, b) => a.analysis!.healthScore - b.analysis!.healthScore)
    // Keep only the first few.
    .slice(0, SHOWN);

  // Build and download the report for one engine, then refresh the recent list.
  const handleDownload = async (engineId: string) => {
    // Mark this engine as busy and clear any old error.
    setBusyId(engineId);
    // Clear any earlier download error before a new download.
    setDownloadError(null);
    // The download may fail, so it is inside a try block.
    try {
      // Ask the server for the PDF and save it in the browser.
      await api.downloadReport(engineId);
      // Reload the list of recent reports, which now includes this one.
      recent.reload();
    // If the download fails, catch the error.
    } catch (err) {
      // Show why the report could not be made.
      setDownloadError(err instanceof Error ? err.message : 'The report could not be generated.');
    // Whatever happens, the busy marker is cleared.
    } finally {
      // The engine is no longer busy.
      setBusyId(null);
    }
  };

  // While the fleet loads for the first time, show a loading message.
  if (fleet.loading && !fleet.data) return <LoadingBlock label="Loading engines…" />;
  // If loading the fleet failed and there is no data, show the error with a retry button.
  if (fleet.error && !fleet.data) return <ErrorBlock message={fleet.error} onRetry={fleet.reload} />;

  // The page: a heading, the engine starting points, and the table of recent reports.
  return (
    // The page container with spacing between its parts.
    <div className="p-6 space-y-5">
      {/* The page heading. */}
      <div>
        {/* The page heading. */}
        <h2 className="text-sm font-semibold text-slate-800">Reports</h2>
        {/* The page description. */}
        <p className="text-xs text-slate-500 mt-0.5">Generate and download engine health assessment reports.</p>
      {/* End of the heading block. */}
      </div>

      {/* The box with the engines that can be reported on. */}
      <div className="bg-white border border-slate-200 rounded-lg p-4">
        {/* The box heading. */}
        <p className="text-xs font-semibold text-slate-700 uppercase tracking-wide mb-3">Generate Engine Report</p>
        {/* What a report contains. */}
        <p className="text-xs text-slate-500 mb-4">Select an engine to generate a full health assessment report, including sensor trend summary, AI key factors, analysis history, and maintenance history.</p>
        {/* A download error, if there was one. */}
        {downloadError && <div className="mb-3"><InlineError message={downloadError} /></div>}
        {/* The list of engines. */}
        <div className="space-y-1.5">
          {/* The message when no engine has an assessment yet. */}
          {notable.length === 0 && (
            // The message shown when no engine has been assessed yet.
            <p className="text-xs text-slate-500">No engine has been assessed yet. Assessments appear once a sensor-data batch has been processed.</p>
          )}
          {/* One row per engine: a download button and an Open button. */}
          {notable.map(engine => (
            // The row; the hover colour shows the download icon in blue.
            <div key={engine.id} className="flex items-center rounded border border-slate-200 hover:bg-slate-50 hover:border-slate-300 transition-colors group">
              {/* The download button covering the main part of the row. */}
              <button
                // The click handler that downloads this engine's report.
                onClick={() => void handleDownload(engine.id)}
                // Disable the button while any download is running.
                disabled={busyId !== null}
                // The row's layout and hover style.
                className="flex-1 flex items-center justify-between px-3 py-2.5 text-left disabled:opacity-60"
              // End of the row button's attributes.
              >
                {/* The engine id and its dataset. */}
                <div className="flex items-center gap-3">
                  {/* The document icon. */}
                  <FileText size={14} className="text-slate-400" />
                  {/* The engine's details area. */}
                  <div>
                    {/* The engine id. */}
                    <span className="font-mono text-sm font-semibold text-slate-800">{engine.id}</span>
                    {/* The dataset and its operating conditions. */}
                    <span className="text-xs text-slate-500 ml-2">{datasetLabel(engine.dataset, engine.operatingConditions)}</span>
                  {/* End of the engine details. */}
                  </div>
                {/* End of the engine row layout. */}
                </div>
                {/* The risk, the Health Score, and the download or busy icon. */}
                <div className="flex items-center gap-3">
                  {/* The risk badge. */}
                  <RiskBadge risk={engine.analysis?.risk} size="sm" />
                  {/* The Health Score, rounded, out of 100 as everywhere else. */}
                  <span className="text-xs text-slate-500">Health {Math.round(engine.analysis!.healthScore)}/100</span>
                  {/* A spinner while this engine's report is built, otherwise the download icon. */}
                  {busyId === engine.id
                    // The spinner while this engine's report is being prepared.
                    ? <Loader2 size={13} className="animate-spin text-blue-500" />
                    // Otherwise the download icon, which turns blue on hover.
                    : <Download size={13} className="text-slate-300 group-hover:text-blue-500 transition-colors" />}
                {/* End of the icon area. */}
                </div>
              {/* End of the row button. */}
              </button>
              {/* The button that opens the engine's details page. */}
              <button onClick={() => onSelectEngine(engine.id)} className="px-3 text-xs font-medium text-blue-600 hover:text-blue-700 border-l border-slate-200 self-stretch">
                {/* The Open link text. */}
                Open
              {/* End of the open button. */}
              </button>
            {/* End of the action row. */}
            </div>
          ))}
        {/* End of the engine list. */}
        </div>
        {/* The note explaining which engines are listed. */}
        <p className="text-[10px] text-slate-400 mt-3">Showing analysed engines with the lowest health scores. Open Engine Details to download a report for any engine.</p>
      {/* End of the engine list box. */}
      </div>

      {/* The box listing the recently generated reports. */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        {/* The box heading. */}
        <div className="px-4 py-3 border-b border-slate-100">
          {/* The heading of the recent reports section. */}
          <p className="text-xs font-semibold text-slate-700 uppercase tracking-wide">Recently Generated</p>
        {/* End of the heading block. */}
        </div>
        {/* Show the error, the empty message, or the table. */}
        {recent.error ? <ErrorBlock message={recent.error} onRetry={recent.reload} /> : (recent.data ?? []).length === 0 ? (
          // No report has been made yet.
          <p className="px-4 py-6 text-xs text-slate-500">No reports have been generated yet.</p>
        // Otherwise, show the table of generated reports.
        ) : (
          // The table of reports.
          <table className="w-full text-sm">
            {/* The column headings. */}
            <thead>
              {/* The table's header row. */}
              <tr className="border-b border-slate-200 bg-slate-50">
                {/* One heading per column. */}
                {['Engine', 'Generated', 'By', 'Size'].map(h => (
                  // One column heading per name.
                  <th key={h} className="text-left px-4 py-2.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">{h}</th>
                ))}
              {/* End of the header row. */}
              </tr>
            {/* End of the table header. */}
            </thead>
            {/* One row per report. */}
            <tbody className="divide-y divide-slate-100">
              {/* One table row for each recent report. */}
              {(recent.data ?? []).map(r => (
                // The row for one report.
                <tr key={r.id}>
                  {/* The engine id. */}
                  <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-800">{r.engineId}</td>
                  {/* When it was generated. */}
                  <td className="px-4 py-3 text-xs font-mono text-slate-600">{formatTimestamp(r.generatedAt)}</td>
                  {/* Who generated it. */}
                  <td className="px-4 py-3 text-xs text-slate-600">{r.generatedBy}</td>
                  {/* The file size, in the same units as uploaded files. */}
                  <td className="px-4 py-3 text-xs text-slate-500">{formatBytes(r.sizeBytes)}</td>
                {/* End of the report row. */}
                </tr>
              ))}
            {/* End of the table body. */}
            </tbody>
          {/* End of the table. */}
          </table>
        )}
      {/* End of the recent reports box. */}
      </div>
    {/* End of the page. */}
    </div>
  );
}
