// The Fleet Overview (supervisors; administrators read it only).
//   * Risk counts, outdated and unassessed engines, the "needs attention" list (Critical and High first), the latest batch,
//     and the full fleet table on the All Engines tab.
//   * Finding engines: a click on a colour of the risk distribution bar (or on its legend) lists the engines of that risk
//     level on the All Engines tab, and the search box in the header suggests matching engines as the person types.
//     App keeps the open tab and the list filters, so they are still in place after a visit to an engine's page.
//   * "Re-analyse fleet" starts a background fleet run (POST /api/fleet/analysis). While it runs the page polls its progress
//     every 2 seconds (GET /api/fleet/analysis) and shows a banner; when it ends, the data and the notifications reload.
//   * A new installation shows EmptyFleet instead of empty charts.

// The React tools: stable callbacks, effects, refs and state.
import { useCallback, useEffect, useRef, useState } from 'react';
// The icons used on the buttons, banners and rows.
import { ChevronRight, AlertTriangle, Play, Loader2, CheckCircle2, Upload } from 'lucide-react';
// The API functions and the shared hooks and helpers.
import { api } from '../../api/endpoints';
// The hook that loads data and tracks loading and errors.
import { useAsync } from '../../hooks/useAsync';
// The batch helpers: progress numbers, status labels, tones and the active-batch check.
import { analysisProgress, BATCH_STATUS_LABELS, BATCH_STATUS_TONES, isBatchActive } from '../../lib/batches';
// The formatters and the risk colours (a Health Score takes the colour of its band).
import { countLabel, datasetLabel, formatTimestamp, RISK_COLORS } from '../../lib/format';
// The types of the engine-list filters and of one risk filter (a risk level, or "All").
import type { EngineFilters, RiskFilter } from '../../lib/engines';
// The types for the summary, engines, batches and jobs.
import type { Batch, Engine, FleetJob, FleetSummary, RiskLevel, Role } from '../../types';
// The shared display pieces used on the page.
import RiskBadge from '../../components/RiskBadge';
// The status badge.
import StatusBadge from '../../components/StatusBadge';
// The remaining life with "cycle" or "cycles".
import RulCycles from '../../components/RulCycles';
// The message shown when the fleet is empty.
import EmptyFleet from '../../components/EmptyFleet';
// The tag for engines with new data.
import NewDataPill from '../../components/NewDataPill';
// The shared engine list of the All Engines tab.
import EngineTable from '../../components/EngineTable';
// The search box that suggests matching engines.
import EngineSearch from '../../components/EngineSearch';
// The error and loading boxes.
import { ErrorBlock, InlineError, LoadingBlock } from '../../components/AsyncState';

// The two tabs of the page: the overview, and the list of every engine.
export type OverviewTab = 'overview' | 'engines';

// The inputs: the role; the open tab and the list filters, which App keeps; and the callbacks for opening engines and
// batches and for a finished fleet run.
interface Props {
  role: Role; // supervisors operate the fleet; administrators see it read-only
  tab: OverviewTab; // the tab on screen
  onTabChange: (tab: OverviewTab) => void; // switches the tab
  filters: EngineFilters; // the search text and the risk level of the All Engines list
  onFiltersChange: (filters: EngineFilters) => void; // stores new list filters
  onSelectEngine: (id: string) => void; // opens an engine's page
  onOpenBatches: (batchId?: string) => void; // opens the Data Batches page, optionally one batch
  onJobFinished: () => void; // a fleet run or batch finished: refresh notifications
}

// How often the progress of a fleet run is read, in milliseconds (2 seconds).
const POLL_MS = 2000;

// The dashboard summarises the fleet from saved results. Supervisors can upload data and start a fleet re-analysis.
export default function SupervisorDashboard({ role, tab, onTabChange, filters, onFiltersChange, onSelectEngine, onOpenBatches, onJobFinished }: Props) {
  // Only supervisors may start operations.
  const canOperate = role === 'supervisor';
  // The fleet summary figures, loaded once.
  const summary = useAsync(api.fleetSummary);
  // The engines needing attention, loaded once.
  const attention = useAsync(api.attention);
  // Every engine, for the search and the All Engines tab; loaded once, and again when a batch or a fleet run finishes.
  const fleet = useAsync(api.engines);
  // The most recent fleet run, or null.
  const [job, setJob] = useState<FleetJob | null>(null);
  // The message of a failed job request, or null.
  const [jobError, setJobError] = useState<string | null>(null);

  // The summary carries the latest job, so a run started earlier (or in another tab) is picked up on load.
  useEffect(() => { if (summary.data) setJob(summary.data.job); }, [summary.data]);

  // Stable references to the reload functions, so the polling effects below are not re-created on every render.
  const reloadSummary = summary.reload;
  // A short name for the attention reload function.
  const reloadAttention = attention.reload;
  // A short name for the engine-list reload function.
  const reloadFleet = fleet.reload;
  // Reload the summary, the attention list and the engine list.
  const reloadAll = useCallback(() => { reloadSummary(); reloadAttention(); reloadFleet(); }, [reloadSummary, reloadAttention, reloadFleet]);

  // While a data batch is being processed, follow it; when it finishes, every figure on the page is refreshed.
  // The newest batch, or null.
  const latestBatch = summary.data?.batches.latest ?? null;
  // True while that batch is still being processed.
  const batchActive = latestBatch !== null && isBatchActive(latestBatch.status);
  // Remembers whether a batch was active on the previous check.
  const wasActive = useRef(false);
  // Poll the summary while a batch runs; when the batch stops being active, reload everything once.
  useEffect(() => {
    // A batch that was active has just finished: refresh the attention list, the engine list and the notifications.
    if (wasActive.current && !batchActive) { reloadAttention(); reloadFleet(); onJobFinished(); }
    // Remember the current state for the next check.
    wasActive.current = batchActive;
    // Nothing to follow: stop here.
    if (!batchActive) return;
    // Reload the summary every two seconds while the batch runs.
    const timer = window.setInterval(reloadSummary, POLL_MS);
    // Cleanup: stop the timer.
    return () => window.clearInterval(timer);
  // Re-run the polling check when these inputs change.
  }, [batchActive, reloadSummary, reloadAttention, reloadFleet, onJobFinished]);

  // While a fleet re-analysis runs, poll its progress; when it ends, refresh every figure on the page.
  // True while a fleet run is in progress.
  const running = job?.status === 'running';
  // Poll the job while it runs; refresh everything when it stops.
  useEffect(() => {
    // Not running: nothing to poll.
    if (!running) return;
    // Read the progress every two seconds.
    const timer = window.setInterval(async () => {
      // A failed read is shown, but polling continues.
      try {
        // The latest job record.
        const latest = await api.fleetJob();
        // Show the new progress.
        setJob(latest);
        // When the run has ended, reload everything and refresh notifications.
        if (latest && latest.status !== 'running') { reloadAll(); onJobFinished(); }
      // If a status check fails, catch the error and keep the last known data.
      } catch (err) {
        // Show why the progress could not be read.
        setJobError(err instanceof Error ? err.message : 'Progress could not be read.');
      }
    // Check the status again after each poll interval.
    }, POLL_MS);
    // Cleanup: stop the timer.
    return () => window.clearInterval(timer);
  // Re-run when the running state or the reload functions change.
  }, [running, reloadAll, onJobFinished]);

  // Starts a fleet re-analysis in the background.
  const startAnalysis = async () => {
    // Clear any old error.
    setJobError(null);
    // The start request may fail, so it is inside a try block.
    try {
      // Show the new run straight away.
      setJob(await api.startFleetAnalysis());
    // If starting the analysis fails, catch the error and show it.
    } catch (err) {
      // Show why it could not start.
      setJobError(err instanceof Error ? err.message : 'The fleet analysis could not be started.');
    }
  };

  // Opens the All Engines tab with the given filters: one risk level from the distribution bar, or a search text from
  // the search box's "Show all" line.
  const showEngines = (next: EngineFilters) => {
    // Apply the filters.
    onFiltersChange(next);
    // Show the list.
    onTabChange('engines');
  };

  // While the overview loads for the first time, show a message.
  if ((summary.loading && !summary.data) || (attention.loading && !attention.data)) return <LoadingBlock label="Loading fleet overview…" />;
  // The first error of the two, if any.
  const failure = summary.error ?? attention.error;
  // A failure, or missing data, shows the error with a retry button.
  if (failure || !summary.data || !attention.data) {
    // Show the error box when the summary cannot be loaded.
    return <ErrorBlock message={failure ?? 'The fleet overview is unavailable.'} onRetry={reloadAll} />;
  }

  // No engines at all: show the first-run explanation, with the latest batch if there is one.
  if (summary.data.total === 0) {
    // The view when the fleet has no data yet.
    return (
      // The page layout for the empty state.
      <div className="p-6">
        {/* The latest batch card, when a batch exists. */}
        {latestBatch && <LatestBatchCard batch={latestBatch} canUpload={canOperate} onOpenBatches={onOpenBatches} />}
        {/* The empty-state explanation. */}
        <EmptyFleet
          // The role of the person who is looking.
          role={role}
          // The counts: no engines yet, and the batches and assessments imported so far.
          counts={{ engines: 0, batches: summary.data.batches.imported, assessments: summary.data.assessments }}
          // The import action, for supervisors only.
          onImport={canOperate ? () => onOpenBatches() : undefined}
          // The view-batches action, for administrators.
          onViewBatches={canOperate ? undefined : () => onOpenBatches()}
        // End of the empty-state attributes.
        />
      {/* End of the page layout. */}
      </div>
    );
  }

  // The normal page: the header with tabs and the re-analyse button, the banners, then the content.
  return (
    // The full-height scrollable column.
    <div className="flex flex-col h-full overflow-auto">
      {/* The header with the two tabs and, for supervisors, the re-analyse button. */}
      <div className="px-6 py-4 border-b border-slate-200 bg-white flex items-center gap-3">
        {/* The overview tab. */}
        <button
          // The button that shows the fleet overview.
          onClick={() => onTabChange('overview')}
          // The button's style: highlighted when this tab is open.
          className={`text-sm font-medium px-3 py-1.5 rounded transition-colors ${tab === 'overview' ? 'bg-slate-100 text-slate-800' : 'text-slate-500 hover:text-slate-700'}`}
        // End of the button's attributes.
        >
          {/* The button label. */}
          Fleet Overview
        {/* End of the button. */}
        </button>
        {/* The tab with the list of every engine. */}
        <button
          // The button that shows all engines.
          onClick={() => onTabChange('engines')}
          // The button's style: highlighted when this tab is open.
          className={`text-sm font-medium px-3 py-1.5 rounded transition-colors ${tab === 'engines' ? 'bg-slate-100 text-slate-800' : 'text-slate-500 hover:text-slate-700'}`}
        // End of the button's attributes.
        >
          {/* The button label. */}
          All Engines
        {/* End of the button. */}
        </button>
        {/* The right side: the engine search on the overview (the list has its own search box), then re-analysis. */}
        <div className="ml-auto flex items-center gap-3">
          {/* The engine search, which suggests matching engines as the person types. */}
          {tab === 'overview' && (
            // The search box; its "Show all" line lists every match on the All Engines tab, at every risk level.
            <EngineSearch engines={fleet.data} error={fleet.error} onSelectEngine={onSelectEngine} onShowAll={search => showEngines({ search, risk: 'All' })} />
          )}
          {/* The re-analyse button: supervisors only; disabled while a run or a batch is going. */}
          {canOperate && (
            // The fleet re-analysis button.
            <button
              // Start a fleet re-analysis when clicked.
              onClick={() => void startAnalysis()}
              // Disable the button while a run or a batch is active.
              disabled={running || batchActive}
              // The tooltip that explains what re-analysis does.
              title="Re-analyses every engine from its stored history. New data is assessed automatically when a batch is uploaded."
              // The button's layout and style.
              className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium border border-slate-200 text-slate-700 rounded hover:bg-slate-50 disabled:opacity-60"
            // End of the button's attributes.
            >
              {/* A spinner while running, otherwise the play icon. */}
              {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
              {/* The button label, changing while a run is in progress. */}
              {running ? 'Re-analysing fleet…' : 'Re-analyse fleet'}
            {/* End of the button. */}
            </button>
          )}
        {/* End of the right side. */}
        </div>
      {/* End of the header bar. */}
      </div>

      {/* The latest batch card. */}
      {latestBatch && (
        // The latest batch area.
        <div className="px-6 pt-4">
          {/* The latest batch card. */}
          <LatestBatchCard batch={latestBatch} canUpload={canOperate} onOpenBatches={onOpenBatches} />
        {/* End of the latest batch area. */}
        </div>
      )}
      {/* The banner about the latest fleet run. */}
      <JobBanner job={job} error={jobError} />

      {/* The overview content, or the list of every engine. */}
      {tab === 'overview' ? (
        // The overview; a click on the risk distribution lists the engines of that level, with no search text.
        <OverviewContent summary={summary.data} attentionEngines={attention.data} onSelectEngine={onSelectEngine} onShowRisk={risk => showEngines({ search: '', risk })} />
      // The All Engines tab once the fleet has loaded: the shared engine list with the filters App keeps.
      ) : fleet.data ? (
        // The engine list.
        <EngineTable engines={fleet.data} filters={filters} onFiltersChange={onFiltersChange} onSelectEngine={onSelectEngine} />
      // The fleet could not be loaded: the error with a retry button.
      ) : fleet.error ? (
        // The error box.
        <ErrorBlock message={fleet.error} onRetry={reloadFleet} />
      // Otherwise the fleet is still loading.
      ) : (
        // The loading message.
        <LoadingBlock label="Loading all engines…" />
      )}
    {/* End of the body. */}
    </div>
  );
}

// The banner about the fleet run: progress while it runs, the failure reason, or the result of the last run.
function JobBanner({ job, error }: { job: FleetJob | null; error: string | null }) {
  // An error reading the progress is shown first.
  if (error) return <div className="px-6 pt-4"><InlineError message={error} /></div>;
  // No run yet: nothing to show.
  if (!job) return null;
  // Running: a progress line with a bar.
  if (job.status === 'running') {
    // The percentage done.
    const pct = job.total ? Math.round((job.completed / job.total) * 100) : 0;
    // The progress box of a running fleet re-analysis.
    return (
      // The progress box.
      <div className="mx-6 mt-4 p-3 rounded border border-blue-100 bg-blue-50 text-xs text-blue-700">
        {/* The progress sentence: completed of total engines and the percentage. */}
        <p className="font-medium">Fleet re-analysis in progress: {job.completed} of {countLabel(job.total, 'engine')} ({pct}%)</p>
        {/* The progress bar. */}
        <div className="mt-2 h-1.5 rounded-full bg-blue-100 overflow-hidden"><div className="h-full bg-blue-600 transition-all" style={{ width: `${pct}%` }} /></div>
      {/* End of the progress box. */}
      </div>
    );
  }
  // Failed: show the reason.
  if (job.status === 'failed') return <div className="px-6 pt-4"><InlineError message={`The last fleet re-analysis failed: ${job.error ?? 'unknown error'}`} /></div>;
  // Completed: a green line with the counts.
  return (
    // The message shown when the last fleet re-analysis has finished.
    <div className="mx-6 mt-4 p-3 rounded border border-green-100 bg-green-50 text-xs text-green-700 flex items-center gap-2">
      {/* The check icon and the finish summary. */}
      <CheckCircle2 size={13} /> Last fleet re-analysis finished {formatTimestamp(job.finishedAt)}: {job.completed - job.failed} of {countLabel(job.total, 'engine')}
      {/* The failed count, when there were failures. */}
      {job.failed > 0 ? `, ${job.failed} failed` : ''}.
    {/* End of the finished message. */}
    </div>
  );
}

/** A compact view of the newest data batch; the Data Batches page has the full history. */
function LatestBatchCard({ batch, canUpload, onOpenBatches }: { batch: Batch; canUpload: boolean; onOpenBatches: (batchId?: string) => void }) {
  // True while the batch is still being processed.
  const active = isBatchActive(batch.status);
  // The analysis progress numbers.
  const progress = analysisProgress(batch);
  // The card: the batch id, when it arrived, its engines, its status, and the buttons.
  return (
    // The card, labelled for screen readers.
    <div className="bg-white border border-slate-200 rounded-lg px-4 py-3 flex flex-wrap items-center gap-x-6 gap-y-2" aria-label="Latest data batch">
      {/* The batch id, which opens the batch. */}
      <div>
        {/* The label above the batch identifier. */}
        <p className="text-[10px] text-slate-400 uppercase tracking-wide">Latest batch</p>
        {/* The batch identifier, a link that opens the batch. */}
        <button onClick={() => onOpenBatches(batch.id)} className="font-mono text-sm font-semibold text-blue-700 hover:underline">{batch.id}</button>
      {/* End of the identifier block. */}
      </div>
      {/* When it was received. */}
      <div>
        {/* The label for the received time. */}
        <p className="text-[10px] text-slate-400 uppercase tracking-wide">Received</p>
        {/* The time the batch was received. */}
        <p className="text-xs font-mono text-slate-700">{formatTimestamp(batch.receivedAt)}</p>
      {/* End of the received block. */}
      </div>
      {/* How many engines it contains. */}
      <div>
        {/* The label for the engine count. */}
        <p className="text-[10px] text-slate-400 uppercase tracking-wide">Engines</p>
        {/* The number of engines in the batch. */}
        <p className="text-xs font-mono text-slate-700">{batch.totalEngines}</p>
      {/* End of the engines block. */}
      </div>
      {/* Its status, and during analysis how many engines are done. */}
      <div className="flex items-center gap-2">
        {/* The status badge of the batch. */}
        <StatusBadge label={BATCH_STATUS_LABELS[batch.status]} tone={BATCH_STATUS_TONES[batch.status]} live={active} />
        {/* When the batch is being analysed, show how far it has got. */}
        {batch.status === 'analyzing' && (
          // The progress count.
          <span className="text-xs text-slate-500">{progress.done} of {countLabel(progress.total, 'engine')} analysed</span>
        )}
      {/* End of the status area. */}
      </div>
      {/* The upload and history buttons, on the right. */}
      <div className="ml-auto flex items-center gap-2">
        {/* Upload another batch: supervisors only, disabled while one is running. */}
        {canUpload && (
          // The button that opens the upload page.
          <button onClick={() => onOpenBatches()} disabled={active}
                  // The button's layout, colours and disabled look.
                  className="flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded text-white disabled:opacity-60" style={{ backgroundColor: '#1d4ed8' }}>
            {/* The upload icon and label. */}
            <Upload size={12} /> Upload another batch
          {/* End of the upload button. */}
          </button>
        )}
        {/* Open the full batch history. */}
        <button onClick={() => onOpenBatches()} className="text-xs font-medium px-3 py-1.5 rounded border border-slate-200 text-slate-700 hover:bg-slate-50">
          {/* The link text: view the batch history. */}
          View batch history
        {/* End of the history link. */}
        </button>
      {/* End of the action row. */}
      </div>
    {/* End of the latest batch card. */}
    </div>
  );
}

// The look of a summary tile, which is a button: a white card that lifts under the mouse, with a focus ring for the
// keyboard; a tile with nothing to list stays plain.
const TILE = 'text-left bg-white border border-slate-200 rounded-lg p-4 cursor-pointer transition-shadow hover:border-slate-300 '
  + 'hover:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 '
  + 'disabled:cursor-default disabled:hover:border-slate-200 disabled:hover:shadow-none';

// The note beside the attention list: how many engines it shows out of all those at High or Critical risk, and the order
// the backend gives them (the most severe first; within a level, the fewest remaining cycles first).
function attentionNote(shown: number, urgent: number): string {
  // The order of the list, in plain words.
  const order = 'most severe first, then the fewest cycles left';
  // Nothing at High or Critical risk: the table says so itself.
  if (urgent === 0) return '';
  // Every urgent engine is in the list.
  if (shown >= urgent) return `${countLabel(urgent, 'engine')} at High or Critical risk · ${order}`;
  // Only the most urgent ones are listed: say of how many (the risk tiles list them all).
  return `The ${shown} most urgent of ${countLabel(urgent, 'engine')} at High or Critical risk · ${order}`;
}

// The overview: summary tiles, the risk distribution, and the engines that need attention.
function OverviewContent({
  // The props of the overview: the summary, the attention list and the select action.
  summary,
  // The attention list of engines.
  attentionEngines,
  // The action that opens an engine.
  onSelectEngine,
  // The action that lists the engines of one risk level.
  onShowRisk,
// The prop types begin.
}: {
  // The fleet summary type.
  summary: FleetSummary;
  // The engines that need attention.
  attentionEngines: Engine[];
  // The select-engine action type.
  onSelectEngine: (id: string) => void;
  // The action that lists the engines of one risk level, or every engine ("All").
  onShowRisk: (risk: RiskFilter) => void;
// The prop types end.
}) {
  // The risk counts from the summary.
  const counts = summary.counts;
  // Percentages are of assessed engines (never less than one, to avoid dividing by zero).
  const total = Math.max(1, summary.total - summary.unanalyzed);
  // The four risk levels with their counts, colours and percentages.
  const riskDistribution = [
    // The critical risk entry: its count and percentage.
    { risk: 'Critical' as RiskLevel, count: counts.Critical, color: RISK_COLORS.Critical, pct: (counts.Critical / total) * 100 },
    // The high risk entry: its count and percentage.
    { risk: 'High' as RiskLevel, count: counts.High, color: RISK_COLORS.High, pct: (counts.High / total) * 100 },
    // The medium risk entry: its count and percentage.
    { risk: 'Medium' as RiskLevel, count: counts.Medium, color: RISK_COLORS.Medium, pct: (counts.Medium / total) * 100 },
    // The low risk entry: its count and percentage.
    { risk: 'Low' as RiskLevel, count: counts.Low, color: RISK_COLORS.Low, pct: (counts.Low / total) * 100 },
  ];

  // The overview: tiles, a distribution bar, and the attention table.
  return (
    // The spacing between the sections.
    <div className="p-6 space-y-6">
      {/* Summary tiles */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        {/* The total number of engines, with how many are unassessed or outdated; selecting it lists every engine. */}
        <button type="button" onClick={() => onShowRisk('All')} title="List every engine." className={TILE}>
          {/* The label for the total engines. */}
          <span className="block text-xs font-medium text-slate-500 uppercase tracking-wide">Total Engines</span>
          {/* The total number of engines. */}
          <span className="block font-mono text-3xl font-bold text-slate-900 mt-2">{summary.total}</span>
          {/* The note under the total. */}
          <span className="block text-xs text-slate-400 mt-1">
            {/* The note: how many are not yet assessed, or All assessed. */}
            {summary.unanalyzed > 0 ? `${summary.unanalyzed} not yet assessed` : 'All assessed'}
            {/* The amber note for engines with new data not yet assessed. */}
            {summary.outdated > 0 && <span className="block text-amber-700">{summary.outdated} with new data not yet assessed</span>}
          {/* End of the note. */}
          </span>
        {/* End of the total card. */}
        </button>
        {/* One tile per risk level; selecting one lists the engines of that level, as the bar below does. */}
        {riskDistribution.map(r => (
          // The card for one risk level, keyed by its name (nothing to list when its count is zero).
          <button key={r.risk} type="button" onClick={() => onShowRisk(r.risk)} disabled={r.count === 0} className={TILE}
                  aria-label={`${r.risk}: ${countLabel(r.count, 'engine')}, ${r.pct.toFixed(0)}% of assessed engines`}
                  title={`${r.risk} risk: ${countLabel(r.count, 'engine')}. Click to see the list.`}>
            {/* The risk level name. */}
            <span className="block text-xs font-medium text-slate-500 uppercase tracking-wide">{r.risk}</span>
            {/* The count, coloured for the risk level. */}
            <span className="block font-mono text-2xl font-bold mt-2" style={{ color: r.color }}>{r.count}</span>
            {/* The bar that shows the share of this risk level. */}
            <span className="block mt-2 h-1 rounded-full bg-slate-100 overflow-hidden">
              {/* The filled part of the bar. */}
              <span className="block h-full rounded-full" style={{ width: `${r.pct}%`, backgroundColor: r.color }} />
            {/* End of the bar. */}
            </span>
            {/* The percentage of assessed engines. */}
            <span className="block text-[10px] text-slate-400 mt-1">{r.pct.toFixed(0)}% of assessed engines</span>
          {/* End of the risk card. */}
          </button>
        ))}
      {/* End of the summary cards row. */}
      </div>

      {/* Risk distribution bar: each colour lists the engines of its risk level on the All Engines tab. */}
      <div className="bg-white border border-slate-200 rounded-lg p-4">
        {/* The heading of the risk distribution. */}
        <p className="text-xs font-semibold text-slate-700 uppercase tracking-wide mb-3">Fleet Risk Distribution</p>
        {/* The stacked bar: one coloured button per risk level that has engines. */}
        <div className="flex h-6 rounded overflow-hidden gap-px">
          {/* One coloured segment for each risk level that has engines. */}
          {riskDistribution.filter(r => r.count > 0).map(r => (
            // One segment: a coloured button for this risk level; it brightens under the mouse.
            <button
              // The key for this segment.
              key={r.risk}
              // A plain button, not a form submit.
              type="button"
              // List the engines of this risk level.
              onClick={() => onShowRisk(r.risk)}
              // The name screen readers announce.
              aria-label={`List the ${countLabel(r.count, 'engine')} at ${r.risk} risk`}
              // The segment's layout and text; under the mouse a lighter colour with a white inner ring, and a dark inner ring
              // when the keyboard focuses it.
              className="flex items-center justify-center text-white text-[10px] font-semibold transition-all cursor-pointer hover:brightness-110 hover:ring-2 hover:ring-inset hover:ring-white/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-slate-900"
              // The segment's width and colour follow its share.
              style={{ width: `${r.pct}%`, backgroundColor: r.color }}
              // The tooltip shown under the mouse.
              title={`${r.risk} risk: ${countLabel(r.count, 'engine')}. Click to see the list.`}
            // End of the segment's attributes.
            >
              {/* The count shown inside the segment. */}
              {r.count}
            {/* End of the segment. */}
            </button>
          ))}
        {/* End of the bar. */}
        </div>
        {/* The legend under the bar. Each entry is a button too, which helps when a segment is too narrow to click. */}
        <div className="flex items-center gap-4 mt-2">
          {/* The legend: one entry for each risk level. */}
          {riskDistribution.map(r => (
            // One legend entry; it is disabled when no engine has this risk level.
            <button key={r.risk} type="button" onClick={() => onShowRisk(r.risk)} disabled={r.count === 0}
                    // The entry's layout, hover and disabled look.
                    className="flex items-center gap-1.5 rounded px-1 -mx-1 cursor-pointer hover:bg-slate-100 disabled:opacity-50 disabled:hover:bg-transparent disabled:cursor-default">
              {/* The colour dot for this risk level. */}
              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: r.color }} />
              {/* The risk level name. */}
              <span className="text-[10px] text-slate-500">{r.risk}</span>
            {/* End of the legend entry. */}
            </button>
          ))}
        {/* End of the legend. */}
        </div>
        {/* How to use the bar, and a reminder that these are indicators, not diagnoses. */}
        <p className="text-[10px] text-slate-400 mt-2">Select a colour to list its engines. Risk levels are decision-support indicators from heuristic thresholds, not maintenance diagnoses.</p>
      {/* End of the distribution card. */}
      </div>

      {/* Engines requiring attention */}
      <div>
        {/* The section heading with its icon and a note about the order. */}
        <div className="flex items-center gap-2 mb-3">
          {/* The warning icon. */}
          <AlertTriangle size={15} className="text-orange-500" />
          {/* The heading of the attention list. */}
          <h2 className="text-sm font-semibold text-slate-800">Engines Requiring Attention</h2>
          {/* How many are shown out of how many, and the order: the backend lists Critical before High, and within a
              level the fewest remaining cycles first. */}
          <span className="text-xs text-slate-500">{attentionNote(attentionEngines.length, counts.Critical + counts.High)}</span>
        {/* End of the heading row. */}
        </div>
        {/* The table of urgent engines. */}
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          {/* The table of engines that need attention. */}
          <table className="w-full text-sm">
            {/* The table's header. */}
            <thead>
              {/* The header row. */}
              <tr className="border-b border-slate-200 bg-slate-50">
                {/* One heading per column. */}
                {['Engine', 'Dataset', 'Health', 'Est. RUL', 'Risk', 'Latest Assessment', ''].map(h => (
                  // One column heading per name.
                  <th key={h} className="text-left px-4 py-2.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">{h}</th>
                ))}
              {/* End of the header row. */}
              </tr>
            {/* End of the table header. */}
            </thead>
            {/* The table body. */}
            <tbody className="divide-y divide-slate-100">
              {/* The message when no engine needs attention. */}
              {attentionEngines.length === 0 && (
                // A single row spanning the table with the message.
                <tr><td colSpan={7} className="px-4 py-8 text-center text-sm text-slate-500">No engines currently require attention.</td></tr>
              )}
              {/* One row per urgent engine; clicking it opens the engine. */}
              {attentionEngines.map(engine => (
                // One row for each engine that needs attention.
                <tr key={engine.id} className="hover:bg-slate-50 cursor-pointer group" onClick={() => onSelectEngine(engine.id)}>
                  {/* The engine id and its type. */}
                  <td className="px-4 py-3">
                    {/* The engine identifier. */}
                    <span className="font-mono font-semibold text-slate-800 text-sm">{engine.id}</span>
                    {/* The engine's dataset type. */}
                    <p className="text-[11px] text-slate-400 mt-0.5">{engine.type}</p>
                  {/* End of the engine cell. */}
                  </td>
                  {/* The dataset with its operating conditions. */}
                  <td className="px-4 py-3 text-xs text-slate-600">{datasetLabel(engine.dataset, engine.operatingConditions)}</td>
                  {/* The health score as one clear figure, coloured by its level, for example 19 / 100. */}
                  <td className="px-4 py-3 font-mono text-sm">
                    {/* The score itself, in the colour of its band. */}
                    <span className="font-semibold" style={{ color: RISK_COLORS[engine.analysis!.healthBand] }}>{Math.round(engine.analysis!.healthScore)}</span>
                    {/* The scale that the score is measured on. */}
                    <span className="text-xs text-slate-400"> / 100</span>
                  </td>
                  {/* The remaining life in cycles. */}
                  <td className="px-4 py-3 font-mono text-xs text-slate-700"><RulCycles rul={engine.analysis!.rul} /></td>
                  {/* The risk badge. */}
                  <td className="px-4 py-3"><RiskBadge risk={engine.analysis!.risk} size="sm" /></td>
                  {/* When it was assessed, and the new-data tag when newer data is not yet assessed. */}
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {/* The time of the latest assessment. */}
                    {formatTimestamp(engine.analysis!.timestamp)}
                    {/* The new-data tag when the newest data is not yet assessed. */}
                    {engine.assessment === 'outdated' && <NewDataPill />}
                  {/* End of the assessment cell. */}
                  </td>
                  {/* The "View" link (the row itself also opens the engine). */}
                  <td className="px-4 py-3 text-right">
                    {/* The view button; its click reaches the row's handler. Its name says which engine it opens. */}
                    <button type="button" aria-label={`View engine ${engine.id}`} className="text-xs font-medium text-blue-600 hover:text-blue-700 flex items-center gap-1 ml-auto rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500">
                      {/* The view label and arrow. */}
                      View <ChevronRight size={12} />
                    {/* End of the view button. */}
                    </button>
                  {/* End of the action cell. */}
                  </td>
                {/* End of the engine row. */}
                </tr>
              ))}
            {/* End of the table body. */}
            </tbody>
          {/* End of the table. */}
          </table>
        {/* End of the table box. */}
        </div>
      {/* End of the card. */}
      </div>
    {/* End of the page. */}
    </div>
  );
}
