// The Engine Details page: everything about one engine, in tabs.
//   Header            engine id, dataset, freshness (latest cycle, data received, last assessment), risk, and actions.
//   Overview          the Health Score gauge, RUL, risk, action and timeframe, and the summary and recommendation text.
//   Sensor Telemetry  the sensor chart (components/TelemetryChart.tsx).
//   AI Analysis       the key sensor factors (SHAP) with their explanations.
//   Analysis History  every past assessment.
//   Maintenance Log   the log, and a form for engineers to add a record.
//   Report pop-up     a preview of the PDF and the download button (GET /api/engines/<id>/report.pdf).
// The open tab is kept in the `tab` state; `{tab === 'overview' && (...)}` draws only the chosen tab.
// Data: useAsync loads the engine, /api/meta, the analysis history and the maintenance records in parallel.
// "Re-run analysis" calls POST /api/engines/<id>/analyses. useLanguageModelWording asks the backend once to have Groq
// reword the shown analysis (only when a Groq key is configured); results never change, only the wording.

// The React tools: state, and unique ids that link form labels to their fields.
import { useId, useState } from 'react';
// The icons used on the buttons, the tabs and the factor cards.
import {
  // The arrow, refresh, download, warning, check, trend, minus, plus, close, clock and spinner icons.
  ArrowLeft, RotateCw, Download, AlertTriangle, CheckCircle2, TrendingUp, TrendingDown,
  // More icons: the minus, plus, close, clock and spinner icons.
  Minus, Plus, X, Clock, Loader2,
// End of the icon import.
} from 'lucide-react';
// The types used by the page.
import type { Analysis, Engine, MaintenanceRecord, Meta, RiskLevel, Role } from '../types';
// The API functions and the hooks that load data and reword analyses.
import { api } from '../api/endpoints';
// The hook that loads data and tracks loading and errors.
import { useAsync } from '../hooks/useAsync';
// The hook that chooses the language model's rewritten wording.
import { useLanguageModelWording } from '../hooks/useLanguageModelWording';
// The formatting helpers, and the risk colours (a Health Score takes the colour of its band).
import { countLabel, datasetLabel, formatDate, formatTimestamp, pluralize, RISK_COLORS } from '../lib/format';
// The shared display pieces.
import RiskBadge from '../components/RiskBadge';
// The health gauge drawn for the engine.
import HealthGauge from '../components/HealthGauge';
// The remaining life with "cycle" or "cycles", as in the other tables.
import RulCycles from '../components/RulCycles';
// The sensor chart for the engine.
import TelemetryChart from '../components/TelemetryChart';
// The freshness helpers: the assessment badge, the basis text, the facts and the notice.
import { AssessmentBadge, dataBasis, FreshnessFacts, OutdatedNotice, receiptText } from '../components/EngineFreshness';
// The error, inline error and loading boxes.
import { ErrorBlock, InlineError, LoadingBlock } from '../components/AsyncState';
// The shared accessible dialog: named for screen readers, focus kept inside, Escape closes it.
import Modal from '../components/Modal';

// The inputs: the engine, the role, and the callbacks for going back and for changes.
interface Props {
  engineId: string; // which engine to show
  role: Role; // who is looking, which decides the buttons
  onBack: () => void; // returns to the fleet page
  onChanged: () => void; // tells App to refresh notifications after an analysis may have raised alerts
}

// The hint shown on the re-run button, explaining that assessments are automatic.
const OPTIONAL_ANALYSIS_HINT = 'Optional: assessments run automatically when a batch with new data is uploaded. '
  // The text shown when an analysis is run again: it uses the engine's complete stored history.
  + 'Re-running uses the engine\'s complete stored history.';

// The tabs of the page.
type Tab = 'overview' | 'telemetry' | 'analysis' | 'history' | 'maintenance';

// The soft background colour of the recommendation box, for each risk level.
const RISK_BG_MAP: Record<RiskLevel, string> = {
  // The background colour of the Critical risk band.
  Critical: '#fef2f2',
  // The background colour of the High risk band.
  High: '#fff7ed',
  // The background colour of the Medium risk band.
  Medium: '#fffbeb',
  // The background colour of the Low risk band.
  Low: '#f0fdf4',
};
// The border colour of the recommendation box, for each risk level.
const RISK_BORDER_MAP: Record<RiskLevel, string> = {
  // The border colour of the Critical risk band.
  Critical: '#fecaca',
  // The border colour of the High risk band.
  High: '#fed7aa',
  // The border colour of the Medium risk band.
  Medium: '#fde68a',
  // The border colour of the Low risk band.
  Low: '#bbf7d0',
};

// Today's date in the user's own time zone, in YYYY-MM-DD form: the default and the latest allowed date of a maintenance
// record. (toISOString() would give the date in UTC, which is yesterday or tomorrow for part of the day in most zones.)
const todayIso = () => {
  // The current moment, read in local time below.
  const now = new Date();
  // The year, the month (getMonth counts from 0) and the day, the last two with a leading zero.
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
};

// Hover help for the two numbers on each key-factor card (no visible method notes on the page).
const TREND_HINT = 'How far this sensor moved over the last 10 cycles, compared with its normal variation for this '
  // The explanation of the sensor sigma values, shown with the factors.
  + 'operating condition (σ = one standard deviation).';
// Hover help for the RUL effect of a factor.
const RUL_EFFECT_HINT = 'Flight cycles this sensor adds to (+) or removes from (−) the estimated remaining life.';

// EngineDetailsPage loads one engine and its histories from the backend and coordinates the tabs and form state.
export default function EngineDetailsPage({ engineId, role, onBack, onChanged }: Props) {
  // The engine with its latest assessment and counts.
  const detail = useAsync(() => api.engine(engineId), [engineId]);
  // The reference lists (sensors, actions, and the rule that Groq is enabled).
  const meta = useAsync(api.meta);
  // The assessment history.
  const history = useAsync(() => api.analyses(engineId), [engineId]);
  // The maintenance log.
  const maintenance = useAsync(() => api.maintenance(engineId), [engineId]);

  // The tab on screen; it starts on the overview.
  const [tab, setTab] = useState<Tab>('overview');
  // True while a manual analysis is running.
  const [analyzing, setAnalyzing] = useState(false);
  // True after an analysis has finished successfully (for the confirmation).
  const [analyzed, setAnalyzed] = useState(false);
  // The message of a failed analysis, or null.
  const [analyzeError, setAnalyzeError] = useState<string | null>(null);
  // True while the maintenance form is open.
  const [showLogForm, setShowLogForm] = useState(false);
  // The chosen maintenance action.
  const [logAction, setLogAction] = useState('');
  // The typed notes.
  const [logNotes, setLogNotes] = useState('');
  // The chosen date, starting from today.
  const [logDate, setLogDate] = useState(todayIso);
  // The message of a failed save, or null.
  const [logError, setLogError] = useState<string | null>(null);
  // True while the maintenance record is saved.
  const [savingLog, setSavingLog] = useState(false);
  // True while the report preview is open.
  const [showReport, setShowReport] = useState(false);

  // The displayed analysis, with the language model's wording once the server has stored it (numbers never change).
  const [reworded, setReworded] = useState<Analysis | null>(null);
  // The stored analysis from the engine detail.
  const storedAnalysis = detail.data?.engine.analysis ?? null;
  // Use the reworded copy only when it is the same analysis; otherwise the stored one.
  const analysis = storedAnalysis && reworded?.id === storedAnalysis.id ? reworded : storedAnalysis;
  // Ask the server to reword the analysis once, when a language model is enabled.
  const rewording = useLanguageModelWording(engineId, analysis, meta.data?.languageModelExplanations === true, setReworded);

  // Runs the real analysis on the server. On failure nothing is replaced, so the previous result stays on screen.
  const handleAnalyze = async () => {
    // Never submit twice.
    if (analyzing) return;
    // Show the running state and clear the old messages.
    setAnalyzing(true);
    // Clear the earlier analysis result when a new run starts.
    setAnalyzed(false);
    // Clear the earlier analysis error.
    setAnalyzeError(null);
    // The analysis may fail, so it is inside a try block.
    try {
      // Run the analysis on the server.
      await api.analyze(engineId);
      // Reload the engine and its history to show the new result.
      detail.reload();
      // Reload the assessment history after a new run.
      history.reload();
      // Show the confirmation and go to the overview.
      setAnalyzed(true);
      // Switch to the overview tab after a run.
      setTab('overview');
      // Tell App that alerts may have changed.
      onChanged();
    // If the run fails, catch the error and show it.
    } catch (err) {
      // Show why the analysis failed.
      setAnalyzeError(err instanceof Error ? err.message : 'The analysis could not be completed.');
    // Whatever happens, stop the analysing state.
    } finally {
      // The running state ends.
      setAnalyzing(false);
    }
  };

  // The record is saved on the server first; the log only shows it once the backend has stored it.
  const handleLogSubmit = async (e: React.FormEvent) => {
    // Stop the browser from reloading the page.
    e.preventDefault();
    // An action must be chosen.
    if (!logAction.trim()) return;
    // Show the saving state and clear the old error.
    setSavingLog(true);
    // Clear any earlier log error.
    setLogError(null);
    // The save may fail, so it is inside a try block.
    try {
      // Save the record.
      await api.logMaintenance(engineId, { action: logAction, notes: logNotes, date: logDate });
      // Reload the log and the engine counts.
      maintenance.reload();
      // Reload the engine details after a maintenance record is saved.
      detail.reload();
      // Clear the form and close it.
      setLogAction('');
      // Clear the log form's notes after saving.
      setLogNotes('');
      // Reset the log date to today after saving.
      setLogDate(todayIso());
      // Hide the log form after saving.
      setShowLogForm(false);
    // If saving fails, catch the error and show it.
    } catch (err) {
      // Show why the record could not be saved.
      setLogError(err instanceof Error ? err.message : 'The record could not be saved.');
    // Whatever happens, stop the saving state.
    } finally {
      // The saving state ends.
      setSavingLog(false);
    }
  };

  // While the engine loads for the first time, show a message.
  if (detail.loading && !detail.data) return <LoadingBlock label="Loading engine…" />;
  // A failure without data shows the error with a retry button.
  if (detail.error && !detail.data) return <ErrorBlock message={detail.error} onRetry={detail.reload} />;
  // No data at all: show nothing.
  if (!detail.data) return null;
  // The engine itself.
  const engine = detail.data.engine;
  // Administrators can see engines but not re-run them.
  const canAnalyze = role !== 'admin';
  // The minimum number of cycles, from the server (5 when not loaded yet).
  const minCycles = meta.data?.minCyclesForAnalysis ?? 5;
  // The message shown when the engine has no assessment yet.
  const emptyAnalysis = (
    // The empty state for an engine with no assessment.
    <EmptyAnalysis recordedCycles={detail.data.recordedCycles} minCycles={minCycles}
                   // The empty state's props: the cycle count, the minimum, the run action and the busy state.
                   onAnalyze={canAnalyze ? () => void handleAnalyze() : undefined} analyzing={analyzing} />
  );

  // Tab keys are the internal state values; labels are the names shown to the user.
  const TABS: { key: Tab; label: string }[] = [
    // The Overview tab.
    { key: 'overview', label: 'Overview' },
    // The Sensor Telemetry tab.
    { key: 'telemetry', label: 'Sensor Telemetry' },
    // The AI Analysis tab.
    { key: 'analysis', label: 'AI Analysis' },
    // The Analysis History tab.
    { key: 'history', label: 'Analysis History' },
    // The Maintenance Log tab.
    { key: 'maintenance', label: 'Maintenance Log' },
  ];

  // The page: header, tabs, the chosen tab's content, and the report preview.
  return (
    // The full-height column.
    <div className="flex flex-col h-full">
      {/* Engine header */}
      <div className="bg-white border-b border-slate-200 px-6 py-4">
        {/* The button that returns to the fleet. */}
        <button
          // Return to the fleet when clicked.
          onClick={onBack}
          // The button's layout and style.
          className="flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-700 mb-3 transition-colors"
        // End of the button's attributes.
        >
          {/* The arrow icon and the label. */}
          <ArrowLeft size={13} /> Back to Fleet
        {/* End of the back button. */}
        </button>
        {/* The identity on the left, the action buttons on the right. */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          {/* The title area of the page. */}
          <div className="min-w-0">
            {/* The engine id, risk badge and assessment state. */}
            <div className="flex flex-wrap items-center gap-3">
              {/* The engine identifier, the risk and the assessment state. */}
              <span className="font-mono font-bold text-xl text-slate-900">{engine.id}</span>
              {/* The risk badge of the current assessment. */}
              <RiskBadge risk={analysis?.risk} size="lg" />
              {/* The assessment state badge. */}
              <AssessmentBadge state={engine.assessment} />
            {/* End of the title row. */}
            </div>
            {/* The engine type and dataset. */}
            <p className="text-sm text-slate-500 mt-0.5">{engine.type} · {datasetLabel(engine.dataset, engine.operatingConditions)}</p>
            {/* The three freshness facts. */}
            <FreshnessFacts engine={engine} />
          {/* End of the title area. */}
          </div>
          {/* The action buttons. */}
          <div className="flex items-center gap-2">
            {/* The re-run button, for roles that may analyse. */}
            {canAnalyze && (
              // The re-run button's wrapper.
              <button
                // Run a new assessment when clicked.
                onClick={() => void handleAnalyze()}
                // Disable the button while a run is in progress.
                disabled={analyzing}
                // The hint that explains the re-run is optional.
                title={OPTIONAL_ANALYSIS_HINT}
                // The button's layout and style.
                className="flex items-center gap-2 px-4 py-2 text-sm font-medium border border-slate-200 text-slate-700 rounded hover:bg-slate-50 transition-colors disabled:opacity-60"
              // End of the re-run button's attributes.
              >
                {/* The spinner while running, otherwise the refresh icon. */}
                {analyzing ? <Loader2 size={14} className="animate-spin" /> : <RotateCw size={14} />}
                {/* The label: Analysing, or Re-run analysis. */}
                {analyzing ? 'Analysing…' : 'Re-run analysis'}
              {/* End of the re-run button. */}
              </button>
            )}
            {/* The report button, which opens the preview; disabled until there is an assessment. */}
            <button
              // Open the report preview when clicked.
              onClick={() => setShowReport(true)}
              // The report is unavailable when there is no assessment.
              disabled={!analysis}
              // The tooltip that explains why the report is unavailable.
              title={analysis ? undefined : 'The engine has no assessment yet'}
              // The button's layout and style.
              className="flex items-center gap-2 px-4 py-2 text-sm font-medium border border-slate-200 text-slate-700 rounded hover:bg-slate-50 transition-colors disabled:opacity-50"
            // End of the report button's attributes.
            >
              {/* The download icon and the label. */}
              <Download size={14} /> Download Report
            {/* End of the report button. */}
            </button>
          {/* End of the action buttons. */}
          </div>
        {/* End of the title block. */}
        </div>

        {/* The notice when newer data is not yet assessed. */}
        <OutdatedNotice engine={engine} role={role} />

        {/* Manual re-analysis status */}
        {analyzing && (
          // The notice shown while the analysis is re-running.
          <div className="mt-3 p-3 rounded border border-blue-100 bg-blue-50 text-xs text-blue-700 space-y-1" role="status">
            {/* The first line of the notice. */}
            <p className="font-medium">Re-running the analysis on the engine's complete stored history…</p>
            {/* The second line: the models that are running. */}
            <p className="text-blue-500">Running the RUL and anomaly models · Calculating SHAP sensor impacts…</p>
          {/* End of the notice. */}
          </div>
        )}
        {/* An analysis error, with a try-again link. */}
        {analyzeError && !analyzing && (
          // The error block shown when a run fails.
          <div className="mt-3">
            {/* The error text, and that the previous assessment is unchanged. */}
            <InlineError message={`${analyzeError} The previous assessment and all records are unchanged.`} />
            {/* The retry button. */}
            <button onClick={() => void handleAnalyze()} className="mt-2 text-xs font-medium text-blue-600 hover:text-blue-700">Try again</button>
          {/* End of the error block. */}
          </div>
        )}
        {/* The success confirmation. */}
        {analyzed && !analyzing && (
          // The success notice shown after a run.
          <div className="mt-3 p-3 rounded border border-green-100 bg-green-50 text-xs text-green-700 flex items-center gap-2" role="status">
            {/* The check icon and the success text. */}
            <CheckCircle2 size={13} /> Analysis complete. The assessment was refreshed.
          {/* End of the success notice. */}
          </div>
        )}
      {/* End of the status area. */}
      </div>

      {/* Tabs */}
      <div className="bg-white border-b border-slate-200 px-6">
        {/* The tab bar. */}
        <div className="flex gap-0">
          {/* One button per tab; the chosen one is underlined in blue. */}
          {TABS.map(t => (
            // One button for each tab.
            <button
              // The key for this tab.
              key={t.key}
              // Switch to this tab when clicked.
              onClick={() => setTab(t.key)}
              // The tab button's style.
              className={`px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
                // The style of the active tab, or of the other tabs.
                tab === t.key
                  // The style of the active tab: blue, with an underline.
                  ? 'border-blue-600 text-blue-700'
                  // The style of the other tabs: grey, with a hover.
                  : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
              }`}
            // End of the tab button's attributes.
            >
              {/* The tab label. */}
              {t.label}
            {/* End of the tab button. */}
            </button>
          ))}
        {/* End of the tab bar. */}
        </div>
      {/* End of the header area. */}
      </div>

      {/* Only the selected tab is mounted; telemetry, history, and maintenance all receive data from this engine context. */}
      <div className="flex-1 overflow-auto p-6">
        {/* The overview, or the no-assessment message. */}
        {tab === 'overview' && (
          // The overview tab, when there is an assessment; otherwise the empty state.
          analysis ? <OverviewTab engine={engine} analysis={analysis} rewording={rewording} recordedCycles={detail.data.recordedCycles}
                                  // The overview tab's props: the engine, the assessment, the wording and the counts.
                                  analysisCount={detail.data.analysisCount} maintenanceCount={detail.data.maintenanceCount} />
            // The empty state.
            : emptyAnalysis
        )}
        {/* The telemetry chart, once the sensor list has loaded. */}
        {tab === 'telemetry' && (
          // The telemetry tab, when the sensor list has loaded.
          meta.data ? <TelemetryChart engineId={engineId} sensors={meta.data.sensors} operatingConditions={engine.operatingConditions} />
            // Otherwise show the error box or a loading message.
            : meta.error ? <ErrorBlock message={meta.error} onRetry={meta.reload} /> : <LoadingBlock label="Loading sensors…" />
        )}
        {/* The key factors, or the no-assessment message. */}
        {tab === 'analysis' && (
          // The AI analysis tab, when there is an assessment.
          analysis ? <AnalysisTab engine={engine} analysis={analysis} rewording={rewording} noFactorText={meta.data?.noSignificantFactor} />
            // The empty state otherwise.
            : emptyAnalysis
        )}
        {/* The assessment history. */}
        {tab === 'history' && <HistoryTab state={history} />}
        {/* The maintenance log and its form. */}
        {tab === 'maintenance' && (
          // The maintenance log tab.
          <MaintenanceTab
            // The data state of the maintenance list.
            state={maintenance}
            // The maintenance actions the form can choose from.
            actions={meta.data?.maintenanceActions ?? []}
            // The role of the person using the tab.
            role={role}
            // Whether the log form is open.
            showForm={showLogForm}
            // Open or close the log form.
            setShowForm={setShowLogForm}
            // The chosen action.
            logAction={logAction}
            // Change the chosen action.
            setLogAction={setLogAction}
            // The notes text.
            logNotes={logNotes}
            // Change the notes text.
            setLogNotes={setLogNotes}
            // The chosen date.
            logDate={logDate}
            // Change the chosen date.
            setLogDate={setLogDate}
            // The error from saving a record.
            error={logError}
            // Whether a save is running.
            saving={savingLog}
            // Save the new record.
            onSubmit={handleLogSubmit}
          // End of the maintenance tab's attributes.
          />
        )}
      {/* End of the page. */}
      </div>

      {/* Report modal */}
      {showReport && analysis && <ReportModal engine={engine} analysis={analysis} meta={meta.data} onClose={() => setShowReport(false)} />}
    {/* End of the component. */}
    </div>
  );
}

// The message shown when an engine has no assessment yet, explaining why and offering a manual run when allowed.
function EmptyAnalysis({ recordedCycles, minCycles, onAnalyze, analyzing }: {
  // The props of the empty state: the cycle count, the minimum, the run action and the busy state.
  recordedCycles: number; minCycles: number; onAnalyze?: () => void; analyzing: boolean;
// The props end.
}) {
  // True when the engine has fewer cycles than an assessment needs.
  const tooFew = recordedCycles < minCycles;
  // The empty state's content.
  return (
    // A centred message with an icon.
    <div className="flex flex-col items-center justify-center py-16 text-center">
      {/* The clock icon. */}
      <Clock size={32} className="text-slate-300 mb-3" />
      {/* The empty-state heading: not assessed yet. */}
      <p className="text-sm text-slate-500 font-medium">This engine has not been assessed yet</p>
      {/* The reason: too few cycles, or the normal automatic path. */}
      <p className="text-xs text-slate-400 mt-1 max-w-md">
        {/* Show the reason the engine has too few cycles, or the automatic-assessment note. */}
        {tooFew
          // The text: the engine has too few cycles for an assessment.
          ? `It has ${countLabel(recordedCycles, 'recorded cycle')}; an assessment needs at least ${minCycles}. It is assessed automatically when a batch adds more data.`
          // The text: it is assessed automatically, and can be assessed now.
          : 'It is assessed automatically when a batch with new data is uploaded. You can also run an assessment now.'}
      {/* End of the explanation. */}
      </p>
      {/* The run button, only when allowed and enough cycles exist. */}
      {onAnalyze && !tooFew && (
        // The button that runs an assessment now.
        <button onClick={onAnalyze} disabled={analyzing} className="mt-4 flex items-center gap-2 px-4 py-2 text-sm font-medium text-white rounded disabled:opacity-70" style={{ backgroundColor: '#1d4ed8' }}>
          {/* The spinner or refresh icon, and the label. */}
          {analyzing ? <Loader2 size={14} className="animate-spin" /> : <RotateCw size={14} />} Run analysis
        {/* End of the button. */}
        </button>
      )}
    {/* End of the empty state. */}
    </div>
  );
}

/** Shown only for the moment the explanation text is being replaced, so a change of wording never surprises the reader. */
function UpdatingNote() {
  // A small status line with a spinner.
  return (
    // The status line while the wording is being rewritten.
    <p className="flex items-center gap-1.5 text-[11px] text-slate-500" role="status">
      {/* The spinner and the text. */}
      <Loader2 size={11} className="animate-spin" /> Updating the explanation…
    {/* End of the status line. */}
    </p>
  );
}

// The overview tab: the summary figures, the assessment text, and the engine information.
function OverviewTab({ engine, analysis, rewording, recordedCycles, analysisCount, maintenanceCount }: {
  // The props of the overview: the engine, the assessment, the wording and the counts.
  engine: Engine; analysis: Analysis; rewording: boolean; recordedCycles: number; analysisCount: number;
  // The counts continue.
  maintenanceCount: number;
// The props end.
}) {
  // The column of figures, text and information.
  return (
    // The overview layout.
    <div className="max-w-3xl space-y-6">
      {/* Summary metrics */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {/* The Health Score gauge. */}
        <div className="bg-white border border-slate-200 rounded-lg p-4 flex flex-col items-center gap-2">
          {/* The health gauge for the assessment. */}
          <HealthGauge score={analysis.healthScore} band={analysis.healthBand} size={80} />
          {/* The health score's caption. */}
          <div className="text-center">
            {/* The caption title. */}
            <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">Health Score</p>
            {/* The caption note: AI-generated estimate. */}
            <p className="text-[10px] text-slate-400 mt-0.5">AI-generated estimate</p>
          {/* End of the health caption. */}
          </div>
        {/* End of the health card. */}
        </div>
        {/* The estimated remaining life. */}
        <div className="bg-white border border-slate-200 rounded-lg p-4 flex flex-col justify-between">
          {/* The remaining-life title. */}
          <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">Est. Remaining Useful Life</p>
          {/* The remaining-life value. */}
          <div>
            {/* The remaining life in flight cycles. */}
            <p className="font-mono text-3xl font-bold text-slate-900">{Math.round(analysis.rul)}</p>
            {/* The unit, singular for one cycle. */}
            <p className="text-xs text-slate-500">{pluralize(Math.round(analysis.rul), 'flight cycle')}</p>
            {/* The note: AI-generated estimate. */}
            <p className="text-[10px] text-slate-400 mt-1">AI-generated estimate</p>
          {/* End of the remaining-life block. */}
          </div>
        {/* End of the remaining-life card. */}
        </div>
        {/* The risk classification and whether abnormal behaviour was flagged. */}
        <div className="bg-white border border-slate-200 rounded-lg p-4 flex flex-col justify-between">
          {/* The risk title. */}
          <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">Risk Classification</p>
          {/* The risk value. */}
          <div>
            {/* The risk badge. */}
            <RiskBadge risk={analysis.risk} size="lg" />
            {/* Whether abnormal behaviour was flagged. */}
            <p className="text-[10px] text-slate-400 mt-2">{analysis.anomalyFlag ? 'Abnormal behaviour flagged' : 'No abnormal behaviour flagged'}</p>
          {/* End of the risk value. */}
          </div>
        {/* End of the risk card. */}
        </div>
        {/* When the latest successful analysis happened. */}
        <div className="bg-white border border-slate-200 rounded-lg p-4 flex flex-col justify-between">
          {/* The title of the latest analysis. */}
          <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">Latest Successful Analysis</p>
          {/* The value block. */}
          <div>
            {/* The date part, then the time part, of the timestamp. */}
            <p className="text-sm font-medium text-slate-700">{formatTimestamp(analysis.timestamp).split(' · ')[0]}</p>
            {/* The time of the analysis, without the date part. */}
            <p className="font-mono text-xs text-slate-500">{formatTimestamp(analysis.timestamp).split(' · ')[1]}</p>
            {/* The cycle and the data basis of the analysis. */}
            <p className="text-[10px] text-slate-400 mt-1">Cycle {analysis.cycle} · {dataBasis(analysis)}</p>
          {/* End of the value block. */}
          </div>
        {/* End of the analysis card. */}
        </div>
      {/* End of the overview layout. */}
      </div>

      {/* The assessment in words, shown once and only here, next to the numbers it describes */}
      <section className="space-y-3" aria-label="Assessment">
        {/* The summary paragraph. */}
        <p className="text-sm text-slate-700 leading-relaxed">{analysis.summary}</p>
        {/* The recommendation box, coloured by the risk level. */}
        <div
          // The recommendation box's style.
          className="rounded-lg p-4 border"
          // The box's colours follow the risk level.
          style={{ backgroundColor: RISK_BG_MAP[analysis.risk], borderColor: RISK_BORDER_MAP[analysis.risk] }}
        // End of the box's attributes.
        >
          {/* The recommendation layout. */}
          <div className="flex items-start gap-2.5">
            {/* The warning icon. */}
            <AlertTriangle size={15} className="flex-shrink-0 mt-0.5 text-orange-500" />
            {/* The recommendation text block. */}
            <div>
              {/* The recommendation title. */}
              <p className="text-xs font-semibold text-slate-700 mb-1 uppercase tracking-wide">Maintenance Recommendation</p>
              {/* The recommendation text. */}
              <p className="text-sm text-slate-700">{analysis.recommendation}</p>
            {/* End of the text block. */}
            </div>
          {/* End of the recommendation layout. */}
          </div>
        {/* End of the recommendation box. */}
        </div>
        {/* A note while the wording is being rewritten. */}
        {rewording && <UpdatingNote />}
      {/* End of the recommendation section. */}
      </section>

      {/* Engine info */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        {/* The engine information card. */}
        <div className="px-4 py-3 border-b border-slate-100">
          {/* The card heading. */}
          <p className="text-xs font-semibold text-slate-700 uppercase tracking-wide">Engine Information</p>
        {/* End of the card heading. */}
        </div>
        {/* The grid of engine facts. */}
        <div className="grid grid-cols-2 divide-x divide-slate-100">
          {/* One label and value per fact. */}
          {[
            // The engine identifier fact.
            ['Engine ID', engine.id],
            // The engine type fact.
            ['Engine Type', engine.type],
            // The dataset fact.
            ['Dataset', datasetLabel(engine.dataset, engine.operatingConditions)],
            // The cycles-recorded fact.
            ['Cycles Recorded', `${recordedCycles} (latest cycle ${engine.currentCycle ?? '—'})`],
            // The latest data receipt fact.
            ['Latest Data Received', receiptText(engine.latestData)],
            // The analysis record count fact.
            ['Analysis Records', countLabel(analysisCount, 'record')],
            // The maintenance record count fact.
            ['Maintenance Records', maintenanceCount === 0 ? 'None recorded' : countLabel(maintenanceCount, 'record')],
          // Build one cell for each fact.
          ].map(([k, v]) => (
            // One fact cell.
            <div key={k} className="px-4 py-3 border-b border-slate-100">
              {/* The fact's label. */}
              <p className="text-[10px] text-slate-400 uppercase tracking-wide">{k}</p>
              {/* The fact's value. */}
              <p className="text-sm text-slate-800 font-medium mt-0.5 font-mono">{v}</p>
            {/* End of the fact cell. */}
            </div>
          ))}
        {/* End of the facts grid. */}
        </div>
      {/* End of the facts card. */}
      </div>
    {/* End of the engine information section. */}
    </div>
  );
}

/** Why the models rated the engine this way. The assessment itself is on the Overview tab and is not repeated here. */
function AnalysisTab({ engine, analysis, rewording, noFactorText }: {
  // The props of the factor list: the engine, the assessment, the wording and the no-factor text.
  engine: Engine; analysis: Analysis; rewording: boolean; noFactorText?: string;
// The props end.
}) {
  // The key factors, or an empty list when the analysis predates them.
  const factors = analysis.factors ?? [];

  // The explanation column: a heading, then one card per factor.
  return (
    // The key-factors layout.
    <div className="max-w-2xl space-y-5">
      {/* The heading row. */}
      <div className="flex items-center justify-between">
        {/* The heading block. */}
        <div>
          {/* The heading: Explainable AI, key factors. */}
          <h2 className="text-sm font-semibold text-slate-800">Explainable AI — Key Factors</h2>
          {/* The description block. */}
          <p className="text-xs text-slate-500 mt-0.5">
            {/* The description: the engine, the assessment time and the data basis. */}
            Contributing sensor trends for {engine.id} · assessed {formatTimestamp(analysis.timestamp)} on {dataBasis(analysis)}
          {/* End of the description. */}
          </p>
        {/* End of the heading block. */}
        </div>
        {/* The label that marks the assessment as AI-generated. */}
        <span className="text-[10px] bg-blue-50 text-blue-700 border border-blue-100 rounded px-2 py-1 font-medium uppercase tracking-wide">
          {/* The label text. */}
          AI-Generated Assessment
        {/* End of the label. */}
        </span>
      {/* End of the heading row. */}
      </div>

      {/* The message when no sensor stood out, or the list of factor cards. */}
      {factors.length === 0 ? (
        // The message shown when no sensor stands out.
        <div className="p-4 rounded border border-amber-200 bg-amber-50 text-xs text-amber-800">
          {/* The text, or the default text when none was given. */}
          {noFactorText ?? 'No individual sensor contribution exceeded the explanation significance threshold.'}
        {/* End of the message box. */}
        </div>
      // Otherwise show the list of factors.
      ) : (
        // The list of factors.
        <div className="space-y-3">
          {/* One card per key factor, ranked from the largest. */}
          {factors.map(f => (
            // One card for each factor.
            <div key={f.sensor} className="bg-white border border-slate-200 rounded-lg p-4">
              {/* The factor card's layout. */}
              <div className="flex items-start gap-3">
                {/* The rank circle. */}
                <div className="w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 bg-slate-100">
                  {/* The rank of the factor. */}
                  <span className="font-mono text-xs font-bold text-slate-600">{f.rank}</span>
                {/* End of the rank block. */}
                </div>
                {/* The factor's main area. */}
                <div className="flex-1">
                  {/* The trend arrow, the sensor name and its symbol. */}
                  <div className="flex items-center gap-2 mb-1">
                    {/* The direction icon and the sensor name. */}
                    {f.direction === 'up' ? <TrendingUp size={13} className="text-orange-500" /> : f.direction === 'down' ? <TrendingDown size={13} className="text-blue-500" /> : <Minus size={13} />}
                    {/* The sensor's full name. */}
                    <span className="text-sm font-semibold text-slate-800">{f.name}</span>
                    {/* The sensor's symbol. */}
                    <span className="font-mono text-[11px] text-slate-400">{f.symbol}</span>
                  {/* End of the name row. */}
                  </div>
                  {/* The trend label, the size of the change, and the RUL effect. */}
                  <div className="flex flex-wrap items-center gap-3 mb-2">
                    {/* The trend label, coloured by direction. */}
                    <span className={`text-xs font-medium ${f.direction === 'up' ? 'text-orange-600' : f.direction === 'down' ? 'text-blue-600' : 'text-slate-500'}`}>
                      {/* The trend label text. */}
                      {f.label}
                    {/* End of the trend label. */}
                    </span>
                    {/* The change value, with a hint on hover. */}
                    <span className="font-mono text-xs text-slate-600" title={TREND_HINT}>{f.change}</span>
                    {/* The effect on remaining life, red when it shortens life, with a hint on hover. */}
                    <span className={`font-mono text-xs ${f.rulImpact < 0 ? 'text-red-600' : 'text-green-600'}`} title={RUL_EFFECT_HINT}>
                      {/* The effect in flight cycles, with a plus sign when it lengthens life. */}
                      {f.rulImpact > 0 ? '+' : ''}{f.rulImpact.toFixed(1)} cycles RUL
                    {/* End of the effect line. */}
                    </span>
                  {/* End of the factor's main area. */}
                  </div>
                  {/* The plain-language explanation of this factor. */}
                  <p className="text-xs text-slate-500 leading-relaxed">{f.explanation}</p>
                {/* The factor's explanation text. */}
                </div>
              {/* End of the factor card's body. */}
              </div>
            {/* End of the factor card. */}
            </div>
          ))}
        {/* End of the factor list. */}
        </div>
      )}

      {/* A note while the wording is being rewritten. */}
      {rewording && <UpdatingNote />}
    {/* End of the factor section. */}
    </div>
  );
}

// The assessment history tab: one row per saved assessment, newest first, with the current one marked.
function HistoryTab({ state }: { state: { data: Analysis[] | undefined; error: string | null; loading: boolean; reload: () => void } }) {
  // While loading for the first time, show a message.
  if (state.loading && !state.data) return <LoadingBlock label="Loading analysis history…" />;
  // A failure without data shows the error with a retry button.
  if (state.error && !state.data) return <ErrorBlock message={state.error} onRetry={state.reload} />;
  // The records, or an empty list.
  const records = state.data ?? [];
  // Analysis records are ordered newest first, so an empty history has its own state and index zero is the current record.
  if (records.length === 0) {
    // The empty state: an icon and two lines.
    return (
      // The empty history.
      <div className="flex flex-col items-center justify-center py-16 text-center">
        {/* The clock icon. */}
        <Clock size={32} className="text-slate-300 mb-3" />
        {/* The empty history heading. */}
        <p className="text-sm text-slate-500 font-medium">No analysis records</p>
        {/* The empty history note. */}
        <p className="text-xs text-slate-400 mt-1">Run an analysis to create the first record.</p>
      {/* End of the empty history. */}
      </div>
    );
  }

  // The table of records.
  return (
    // The analysis history table.
    <div className="max-w-3xl">
      {/* The history heading. */}
      <h2 className="text-sm font-semibold text-slate-800 mb-4">Analysis History</h2>
      {/* The table box. */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        {/* The history table. */}
        <table className="w-full text-sm">
          {/* The table header. */}
          <thead>
            {/* The header row. */}
            <tr className="border-b border-slate-200 bg-slate-50">
              {/* One heading per column. */}
              {['Date & Time', 'Health Score', 'Est. RUL', 'Risk', 'Data', 'Trigger', ''].map(h => (
                // One column heading per name.
                <th key={h} className="text-left px-4 py-2.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">{h}</th>
              ))}
            {/* End of the header row. */}
            </tr>
          {/* End of the table header. */}
          </thead>
          {/* The table body. */}
          <tbody className="divide-y divide-slate-100">
            {/* One row per assessment; the first one (index 0) is the current record. */}
            {records.map((a, i) => (
              // One row for each assessment.
              <tr key={a.id} className="hover:bg-slate-50">
                {/* When it was made. */}
                <td className="px-4 py-3 text-xs text-slate-600 font-mono">{formatTimestamp(a.timestamp)}</td>
                {/* The Health Score bar and number. */}
                <td className="px-4 py-3">
                  {/* The health cell layout. */}
                  <div className="flex items-center gap-2">
                    {/* The health bar. */}
                    <div className="w-16 h-1.5 rounded-full bg-slate-100 overflow-hidden">
                      {/* The filled bar: as wide as the score, in the colour of the score's band. */}
                      <div className="h-full rounded-full" style={{ width: `${a.healthScore}%`, backgroundColor: RISK_COLORS[a.healthBand] }} />
                    {/* End of the bar. */}
                    </div>
                    {/* The health number, out of 100 as everywhere else. */}
                    <span className="font-mono text-xs text-slate-700">{Math.round(a.healthScore)}/100</span>
                  {/* End of the health cell layout. */}
                  </div>
                {/* End of the health cell. */}
                </td>
                {/* The remaining life in cycles. */}
                <td className="px-4 py-3 font-mono text-xs text-slate-700"><RulCycles rul={a.rul} /></td>
                {/* The risk badge. */}
                <td className="px-4 py-3"><RiskBadge risk={a.risk} size="sm" /></td>
                {/* The newest batch the assessment included. */}
                <td className="px-4 py-3 text-xs font-mono text-slate-500">{a.batchId ? `up to ${a.batchId}` : '—'}</td>
                {/* What started it, and who asked for it. */}
                <td className="px-4 py-3 text-xs text-slate-500">{a.trigger}{a.requestedBy ? ` · ${a.requestedBy}` : ''}</td>
                {/* The "Current" tag on the first row. */}
                <td className="px-4 py-3 text-right">
                  {/* The Current tag on the newest assessment. */}
                  {i === 0 && <span className="text-[10px] bg-blue-50 text-blue-600 border border-blue-100 rounded px-1.5 py-0.5 font-medium">Current</span>}
                {/* End of the assessment cell. */}
                </td>
              {/* End of the history row. */}
              </tr>
            ))}
          {/* End of the table body. */}
          </tbody>
        {/* End of the table. */}
        </table>
      {/* End of the table box. */}
      </div>
    {/* End of the history section. */}
    </div>
  );
}

// The inputs of the maintenance tab: the log state, the form values and their setters, and the save action.
interface MaintenanceTabProps {
  // The props of the maintenance tab: the list state and the form state.
  state: { data: MaintenanceRecord[] | undefined; error: string | null; loading: boolean; reload: () => void };
  // The props continue.
  actions: string[]; // the fixed list of actions to choose from
  role: Role; // only engineers may add records
  showForm: boolean; // whether the form is open
  // The props: whether the form is open and how to open or close it.
  setShowForm: (v: boolean) => void;
  // The chosen action.
  logAction: string;
  // Change the chosen action.
  setLogAction: (v: string) => void;
  // The notes text.
  logNotes: string;
  // Change the notes text.
  setLogNotes: (v: string) => void;
  // The chosen date.
  logDate: string;
  // Change the chosen date.
  setLogDate: (v: string) => void;
  error: string | null; // the message of a failed save
  saving: boolean; // true while the record is saved
  onSubmit: (e: React.FormEvent) => void; // saves the record
}

// The maintenance log tab: the list of records, and a form for engineers to add one.
function MaintenanceTab({
  // The props are read together.
  state, actions, role, showForm, setShowForm, logAction, setLogAction, logNotes, setLogNotes, logDate, setLogDate,
  // The error, saving state and submit action are read together.
  error, saving, onSubmit,
// The props type is used.
}: MaintenanceTabProps) {
  // The start of the ids that link each label of the log form to its field.
  const fieldId = useId();
  // While loading for the first time, show a message.
  if (state.loading && !state.data) return <LoadingBlock label="Loading maintenance log…" />;
  // A failure without data shows the error with a retry button.
  if (state.error && !state.data) return <ErrorBlock message={state.error} onRetry={state.reload} />;
  // The records, or an empty list.
  const log = state.data ?? [];

  // The header, the form when open, and the list or the empty message.
  return (
    // The maintenance tab layout.
    <div className="max-w-2xl space-y-4">
      {/* The heading and the add button. */}
      <div className="flex items-center justify-between">
        {/* The maintenance heading. */}
        <h2 className="text-sm font-semibold text-slate-800">Maintenance Log</h2>
        {/* Only engineers can add records; supervisors and admins can still review the shared log. */}
        {role === 'engineer' && !showForm && (
          // The button that opens the log form.
          <button
            // Open the log form when clicked.
            onClick={() => setShowForm(true)}
            // The button's layout and style.
            className="flex items-center gap-1.5 text-sm font-medium text-white px-3 py-1.5 rounded transition-colors"
            // The button's blue colour.
            style={{ backgroundColor: '#1d4ed8' }}
          // End of the button's attributes.
          >
            {/* The plus icon and the label. */}
            <Plus size={13} /> Log Maintenance Action
          {/* End of the button. */}
          </button>
        )}
      {/* End of the heading row. */}
      </div>

      {/* The new-record form, shown only when opened. */}
      {showForm && (
        // The log form.
        <form onSubmit={onSubmit} className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
          {/* The form heading. */}
          <h3 className="text-xs font-semibold text-slate-700 uppercase tracking-wide">New Maintenance Record</h3>
          {/* The error shown on the form. */}
          {error && <InlineError message={error} />}
          {/* The three fields in one row. */}
          <div className="grid grid-cols-3 gap-3">
            {/* The action drop-down. */}
            <div className="col-span-2 space-y-1.5">
              {/* The action label. */}
              <label htmlFor={`${fieldId}-action`} className="text-xs font-medium text-slate-600">Action Performed</label>
              {/* The action selector. */}
              <select
                // Linked to its label.
                id={`${fieldId}-action`}
                // Its value.
                value={logAction}
                // Update the chosen action.
                onChange={e => setLogAction(e.target.value)}
                // The action is required.
                required
                // The selector's style.
                className="w-full border border-slate-200 rounded px-3 py-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white"
              // End of the selector's attributes.
              >
                {/* The placeholder option. */}
                <option value="">Select action…</option>
                {/* One option for each maintenance action. */}
                {actions.map(a => <option key={a} value={a}>{a}</option>)}
              {/* End of the selector. */}
              </select>
            {/* End of the action field. */}
            </div>
            {/* The date, which cannot be in the future. */}
            <div className="space-y-1.5">
              {/* The date label. */}
              <label htmlFor={`${fieldId}-date`} className="text-xs font-medium text-slate-600">Date Performed</label>
              {/* The date input. */}
              <input
                // Linked to its label.
                id={`${fieldId}-date`}
                // Its type: a date.
                type="date"
                // Its value.
                value={logDate}
                // No date after today (the user's own date, as for the default).
                max={todayIso()}
                // Update the chosen date.
                onChange={e => setLogDate(e.target.value)}
                // The date is required.
                required
                // The input's style.
                className="w-full border border-slate-200 rounded px-3 py-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
              // End of the date input.
              />
            {/* End of the date field. */}
            </div>
          {/* End of the row of fields. */}
          </div>
          {/* The optional notes, limited to 1000 characters. */}
          <div className="space-y-1.5">
            {/* The notes label. */}
            <label htmlFor={`${fieldId}-notes`} className="text-xs font-medium text-slate-600">Notes</label>
            {/* The notes text area. */}
            <textarea
              // Linked to its label.
              id={`${fieldId}-notes`}
              // Its value.
              value={logNotes}
              // Update the notes as the person types.
              onChange={e => setLogNotes(e.target.value)}
              // Three rows tall.
              rows={3}
              // At most 1000 characters.
              maxLength={1000}
              // The hint shown inside the empty notes box.
              placeholder="Optional notes…"
              // The notes style.
              className="w-full border border-slate-200 rounded px-3 py-2 text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
            // End of the notes field.
            />
          {/* End of the notes block. */}
          </div>
          {/* The note: the record is stored under the person's name. */}
          <p className="text-[11px] text-slate-400">The record is stored under your name.</p>
          {/* The cancel and save buttons. */}
          <div className="flex items-center gap-2 justify-end">
            {/* The form's button row. */}
            <button type="button" onClick={() => setShowForm(false)} className="px-3 py-1.5 text-sm text-slate-600 border border-slate-200 rounded hover:bg-slate-50">Cancel</button>
            {/* The save button. */}
            <button type="submit" disabled={saving} className="px-3 py-1.5 text-sm font-medium text-white rounded disabled:opacity-70" style={{ backgroundColor: '#1d4ed8' }}>
              {/* The save label, changing while saving. */}
              {saving ? 'Saving…' : 'Save Record'}
            {/* End of the save button. */}
            </button>
          {/* End of the button row. */}
          </div>
        {/* End of the form. */}
        </form>
      )}

      {/* The empty message, or the table of records. */}
      {log.length === 0 ? (
        // The empty-state box.
        <div className="bg-white border border-slate-200 rounded-lg flex flex-col items-center justify-center py-12 text-center">
          {/* The empty heading. */}
          <p className="text-sm text-slate-500 font-medium">No maintenance actions recorded</p>
          {/* The empty note. */}
          <p className="text-xs text-slate-400 mt-1">No maintenance actions have been recorded for this engine.</p>
        {/* End of the empty box. */}
        </div>
      // Otherwise show the table.
      ) : (
        // The table box.
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          {/* The table. */}
          <table className="w-full text-sm">
            {/* The table header. */}
            <thead>
              {/* The header row. */}
              <tr className="border-b border-slate-200 bg-slate-50">
                {/* One heading per column. */}
                {['Date', 'Action', 'Performed By', 'Notes'].map(h => (
                  // One column heading per name.
                  <th key={h} className="text-left px-4 py-2.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">{h}</th>
                ))}
              {/* End of the header row. */}
              </tr>
            {/* End of the table header. */}
            </thead>
            {/* The table body. */}
            <tbody className="divide-y divide-slate-100">
              {/* One row per record. */}
              {log.map(r => (
                // One row for each maintenance record.
                <tr key={r.id} className="hover:bg-slate-50">
                  {/* The date cell. */}
                  <td className="px-4 py-3 text-xs font-mono text-slate-600 whitespace-nowrap">{formatDate(r.date)}</td>
                  {/* The action cell. */}
                  <td className="px-4 py-3 text-xs text-slate-700 font-medium">{r.action}</td>
                  {/* The person who did the work. */}
                  <td className="px-4 py-3 text-xs text-slate-600">{r.performedBy}</td>
                  {/* The notes cell, or a dash when empty. */}
                  <td className="px-4 py-3 text-xs text-slate-500">{r.notes || '—'}</td>
                {/* End of the record row. */}
                </tr>
              ))}
            {/* End of the table body. */}
            </tbody>
          {/* End of the table. */}
          </table>
        {/* End of the table box. */}
        </div>
      )}
    {/* End of the tab. */}
    </div>
  );
}

// The report preview dialog: shows the same figures as the PDF, and downloads the PDF on request.
function ReportModal({ engine, analysis, meta, onClose }: { engine: Engine; analysis: Analysis; meta?: Meta; onClose: () => void }) {
  // True while the PDF is being generated.
  const [downloading, setDownloading] = useState(false);
  // The message of a failed download, or null.
  const [error, setError] = useState<string | null>(null);

  // The PDF is generated on the server from the saved analysis; this modal only previews the same values.
  const download = async () => {
    // Show the working state and clear the old error.
    setDownloading(true);
    // Clear any earlier download error.
    setError(null);
    // The download may fail, so it is inside a try block.
    try {
      // Ask the server for the PDF and save it.
      await api.downloadReport(engine.id);
    // If the download fails, catch the error and show it.
    } catch (err) {
      // Show why the report could not be made.
      setError(err instanceof Error ? err.message : 'The report could not be generated.');
    // Whatever happens, stop the downloading state.
    } finally {
      // The working state ends.
      setDownloading(false);
    }
  };

  // The key factors shown in the preview.
  const factors = analysis.factors ?? [];
  // The dialog: a dark backdrop with a scrollable white card.
  return (
    // The dialog, named for screen readers: a scrollable card over a dark backdrop (Escape or the backdrop closes it).
    <Modal label="Engine Health Assessment Report" onClose={onClose} layer="flex items-center justify-center p-4"
           // The backdrop's colour, and the card's size and scrolling.
           backdrop="absolute inset-0 bg-black/30" panel="relative bg-white rounded-lg shadow-2xl w-full max-w-2xl max-h-[85vh] overflow-auto">
      {/* The header with the download and close buttons. */}
      <div className="sticky top-0 bg-white border-b border-slate-200 px-6 py-4 flex items-center justify-between">
        {/* The report preview's heading. */}
        <h2 className="text-sm font-semibold text-slate-800">Engine Health Assessment Report</h2>
        {/* The buttons on the report header. */}
        <div className="flex items-center gap-2">
          {/* The download button: it shows a spinner while the PDF is prepared. */}
          <button onClick={() => void download()} disabled={downloading} className="flex items-center gap-1.5 text-sm font-medium text-white px-3 py-1.5 rounded disabled:opacity-70" style={{ backgroundColor: '#1d4ed8' }}>
            {/* The spinner or the download icon, and the label. */}
            {downloading ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />} {downloading ? 'Generating…' : 'Download PDF'}
          {/* End of the button. */}
          </button>
          {/* The close button for the report preview. */}
          <button onClick={onClose} className="p-1.5 rounded hover:bg-slate-100 text-slate-500" aria-label="Close report preview">
            {/* The close icon. */}
            <X size={16} />
          {/* End of the close button. */}
          </button>
        {/* End of the header buttons. */}
        </div>
      {/* End of the report header. */}
      </div>

      {/* The preview body. */}
      <div className="px-8 py-6 space-y-6 text-sm">
        {/* A download error, if there was one. */}
        {error && <InlineError message={error} />}
        {/* The report title block. */}
        <div>
          {/* The report's title block. */}
          <div className="flex items-center gap-3 mb-1">
            {/* The product name on the report. */}
            <span className="font-bold text-2xl text-slate-900">AeroGuard</span>
            {/* The report's subtitle. */}
            <span className="text-xs text-slate-500">Engine Health Assessment</span>
          {/* End of the title row. */}
          </div>
          {/* The rule under the title. */}
          <div className="h-px bg-slate-200 mt-2" />
        {/* End of the title block. */}
        </div>

        {/* The engine facts, as a grid of label and value. */}
        <div className="grid grid-cols-2 gap-4 text-xs">
          {/* The report's facts: one row for each item. */}
          {[
            // The engine identifier.
            ['Engine', engine.id],
            // The engine type.
            ['Engine Type', engine.type],
            // The dataset.
            ['Dataset', datasetLabel(engine.dataset, engine.operatingConditions)],
            // The cycle that was assessed.
            ['Cycle Assessed', String(analysis.cycle)],
            // The assessment date.
            ['Assessment Date', formatTimestamp(analysis.timestamp)],
            // The data the assessment was based on.
            ['Assessment Based On', dataBasis(analysis)],
            // The latest data received.
            ['Latest Data Received', receiptText(engine.latestData)],
            // The trigger of the assessment.
            ['Trigger', analysis.trigger],
          // Build one row for each fact.
          ].map(([k, v]) => (
            // One fact.
            <div key={k}>
              {/* The fact's label. */}
              <p className="text-slate-400 uppercase tracking-wide font-semibold">{k}</p>
              {/* The fact's value. */}
              <p className="font-mono text-slate-800 mt-0.5">{v}</p>
            {/* End of the fact. */}
            </div>
          ))}
        {/* End of the facts list. */}
        </div>
        {/* The warning when newer data is not yet assessed. */}
        {engine.assessment === 'outdated' && (
          // The warning when newer data exists.
          <p className="text-xs p-3 rounded border border-amber-200 bg-amber-50 text-amber-900">
            {/* The warning text. */}
            Newer data was received after this assessment and has not been assessed successfully yet. The report describes the
            {/* The rest of the warning text. */}
            engine as of {dataBasis(analysis)}.
          {/* End of the warning. */}
          </p>
        )}

        {/* A rule between the sections. */}
        <div className="h-px bg-slate-200" />

        {/* The three headline numbers. */}
        <div>
          {/* The health summary heading. */}
          <h3 className="text-xs font-semibold text-slate-700 uppercase tracking-wide mb-3">Health Summary</h3>
          {/* The three summary figures. */}
          <div className="grid grid-cols-3 gap-3">
            {/* Build the summary figures. */}
            {[
              // The health score figure.
              { label: 'Health Score', value: `${Math.round(analysis.healthScore)} / 100` },
              // The estimated remaining life figure.
              { label: 'Estimated RUL', value: countLabel(Math.round(analysis.rul), 'cycle') },
              // The risk figure.
              { label: 'Risk Classification', value: analysis.risk },
            // One box for each figure.
            ].map(m => (
              // One figure box.
              <div key={m.label} className="border border-slate-200 rounded p-3 text-center">
                {/* The figure's value. */}
                <p className="font-mono font-bold text-xl text-slate-900">{m.value}</p>
                {/* The figure's label. */}
                <p className="text-[10px] text-slate-400 uppercase tracking-wide mt-1">{m.label}</p>
              {/* End of the figure box. */}
              </div>
            ))}
          {/* End of the figures row. */}
          </div>
        {/* End of the summary section. */}
        </div>

        {/* The recommendation. */}
        <div>
          {/* The recommendation heading. */}
          <h3 className="text-xs font-semibold text-slate-700 uppercase tracking-wide mb-2">Maintenance Recommendation</h3>
          {/* The recommendation text. */}
          <p className="text-slate-600 text-xs leading-relaxed">{analysis.recommendation}</p>
        {/* End of the recommendation section. */}
        </div>

        {/* The key factors, or the standard sentence when none stood out. */}
        <div>
          {/* The key-factor heading. */}
          <h3 className="text-xs font-semibold text-slate-700 uppercase tracking-wide mb-2">AI Key Factors</h3>
          {/* When there are no factors, show the no-factor text. */}
          {factors.length === 0 ? (
            // The no-factor text.
            <p className="text-xs text-slate-500">{meta?.noSignificantFactor}</p>
          // Otherwise show the factors.
          ) : (
            // The list of factors.
            <div className="space-y-2">
              {/* One line for each factor. */}
              {factors.map(f => (
                // The factor line's layout.
                <div key={f.sensor} className="flex items-start gap-2 text-xs">
                  {/* The arrow for the direction of the trend. */}
                  <span className="text-slate-400 w-4">{f.direction === 'up' ? '↑' : f.direction === 'down' ? '↓' : '→'}</span>
                  {/* The factor's text. */}
                  <div>
                    {/* The sensor name. */}
                    <span className="font-semibold text-slate-700">{f.name}</span>
                    {/* The change in the sensor. */}
                    <span className="text-slate-500 ml-2">{f.change}</span>
                  {/* End of the factor's text. */}
                  </div>
                {/* End of the factor line. */}
                </div>
              ))}
            {/* End of the factor list. */}
            </div>
          )}
        {/* End of the factors section. */}
        </div>

        {/* The disclaimer that the server supplies. */}
        <div className="border-t border-slate-200 pt-4 text-[10px] text-slate-400 leading-relaxed">
          {/* The disclaimer text. */}
          {meta?.disclaimer}
        {/* End of the disclaimer box. */}
        </div>
      {/* End of the report body. */}
      </div>
    {/* End of the report dialog. */}
    </Modal>
  );
}
