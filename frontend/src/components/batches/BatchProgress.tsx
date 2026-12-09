// The six-step processing visual (Receiving, Validating, Importing, Analysing, Updating, Completing) with a progress bar.
// Each step's state and text come from lib/batches.ts batchStages(), i.e. from the backend's real status and counts;
// this component only draws them.

// The icons for the step states and the buttons.
import { AlertTriangle, Check, Loader2, Minus, RotateCw, X } from 'lucide-react';
// The helpers and labels from lib/batches.ts, and the Stage and StageState types.
import {
  // The progress helpers and the status labels, tones and stage types from the batch library.
  analysisProgress, BATCH_STATUS_LABELS, BATCH_STATUS_TONES, batchStages, isBatchActive, type Stage, type StageState,
// End of the imports from the batch library.
} from '../../lib/batches';
// The Batch type.
import type { Batch } from '../../types';
// "1 engine" or "707 engines", with thousands separators.
import { countLabel } from '../../lib/format';
// The status badge shown beside the title.
import StatusBadge from '../StatusBadge';

// The inputs: the batch (or null while the file is sent), the upload flag, and the button actions.
interface Props {
  batch: Batch | null; // null while the file is still being sent
  uploading?: boolean; // true while the file is being sent
  onViewDetails?: () => void; // opens the batch details
  onRetry?: () => void; // shown when analyses failed and the user may retry
  retrying?: boolean; // true while a retry is being requested
}

// The circle style for each step state.
const NODE_STYLES: Record<StageState, string> = {
  // Not reached yet: a white circle with a light border.
  pending: 'border-slate-200 bg-white text-slate-300',
  // Running now: a blue circle with a soft glow.
  active: 'border-blue-600 bg-blue-600 text-white shadow-[0_0_0_4px_rgba(37,99,235,0.15)]',
  // Finished: green.
  done: 'border-green-600 bg-green-600 text-white',
  // Finished with a warning: amber.
  warning: 'border-amber-500 bg-amber-500 text-white',
  // Failed: red.
  failed: 'border-red-600 bg-red-600 text-white',
  // Not applicable: a faint grey circle.
  skipped: 'border-slate-200 bg-slate-50 text-slate-300',
};

// The icon shown inside a step's circle, chosen from its state.
function StageIcon({ state, index }: { state: StageState; index: number }) {
  // Running: a spinner.
  if (state === 'active') return <Loader2 size={14} className="animate-spin" />;
  // Finished: a tick.
  if (state === 'done') return <Check size={14} />;
  // Warning: a warning triangle.
  if (state === 'warning') return <AlertTriangle size={13} />;
  // Failed: a cross.
  if (state === 'failed') return <X size={14} />;
  // Skipped: a dash.
  if (state === 'skipped') return <Minus size={14} />;
  // Otherwise (pending): the step number.
  return <span className="text-[11px] font-semibold">{index + 1}</span>;
}

// The line between two steps. It flows while the next step is running, and turns green once both steps are reached.
function Connector({ from, to }: { from: Stage; to: Stage }) {
  // True while the next step is running.
  const flowing = to.state === 'active';
  // True when both steps have been reached (neither is pending or skipped).
  const reached = !flowing && from.state !== 'pending' && from.state !== 'skipped' && to.state !== 'pending' && to.state !== 'skipped';
  // The thin bar between the circles, hidden on small screens and hidden from screen readers.
  return (
    // The bar's track, grey.
    <div className="hidden sm:block flex-1 h-1 mt-[15px] mx-1 rounded-full bg-slate-200 overflow-hidden" aria-hidden>
      {/* The fill: animated while flowing, green when reached, empty otherwise. */}
      <div className={`h-full w-full rounded-full ${flowing ? 'data-flow' : reached ? 'bg-green-500' : ''}`} />
    {/* End of the title area. */}
    </div>
  );
}

/** The processing pipeline of a batch: every stage, number and percentage comes from the backend. */
export default function BatchProgress({ batch, uploading = false, onViewDetails, onRetry, retrying = false }: Props) {
  // The six steps with their states and details.
  const stages = batchStages(batch, uploading);
  // True while the batch (or the upload) is still in progress.
  const active = batch ? isBatchActive(batch.status) : uploading;
  // The step that is running right now, if any.
  const current = stages.find(s => s.state === 'active');
  // The analysis progress numbers, when there is a batch.
  const progress = batch ? analysisProgress(batch) : null;
  // True when exact progress can be shown: the batch is analysing and there are engines to analyse.
  const measurable = batch?.status === 'analyzing' && progress !== null && progress.total > 0;

  // The panel: a header, the six steps, the progress bar, and the action buttons.
  return (
    // The panel, labelled for screen readers.
    <section className="bg-white border border-slate-200 rounded-lg p-5 space-y-5" aria-label="Batch processing progress">
      {/* The header: the batch id and the current step, with the status badge. */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        {/* The batch id and the current step name. */}
        <div>
          {/* The batch id, or "New batch" before the batch exists. */}
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide">
            {/* The title: the batch identifier, or New batch. */}
            {batch ? `Batch ${batch.id}` : 'New batch'}
          {/* End of the title line. */}
          </p>
          {/* The running step, or the status name, or "Ready". */}
          <p className="text-sm font-semibold text-slate-800 mt-0.5">
            {/* The subtitle: the running step, the status label, or Ready. */}
            {current ? `${current.label}…` : batch ? BATCH_STATUS_LABELS[batch.status] : 'Ready'}
          {/* End of the subtitle line. */}
          </p>
        {/* End of the header text area. */}
        </div>
        {/* The status badge, once the batch exists. */}
        {batch && <StatusBadge label={BATCH_STATUS_LABELS[batch.status]} tone={BATCH_STATUS_TONES[batch.status]} live={active} />}
        {/* While only the file is being sent, show an "Uploading" badge. */}
        {!batch && uploading && <StatusBadge label="Uploading" tone="info" live />}
      {/* End of the header row. */}
      </div>

      {/* The six steps in a list: a row on wide screens, a column on narrow ones. */}
      <ol className="flex flex-col sm:flex-row sm:items-start gap-3 sm:gap-0">
        {/* One item per step. */}
        {stages.map((stage, i) => (
          // The item for this step; the connector to the next step is drawn inside it.
          <li key={stage.key} className="flex sm:flex-1 sm:flex-col items-start sm:items-stretch gap-3 sm:gap-0 min-w-0">
            {/* The circle and the connector line to the next step. */}
            <div className="flex items-start sm:w-full">
              {/* The step's circle, coloured by its state, with its icon. */}
              <span className={`flex-shrink-0 flex items-center justify-center w-8 h-8 rounded-full border-2 transition-all duration-500 ${NODE_STYLES[stage.state]}`}
                    // The state and the accessible label of each stage.
                    data-state={stage.state} aria-label={`${stage.label}: ${stage.state}`}>
                {/* The icon of the stage. */}
                <StageIcon state={stage.state} index={i} />
              {/* End of the stage icon. */}
              </span>
              {/* The line to the next step, except after the last step. */}
              {i < stages.length - 1 && <Connector from={stage} to={stages[i + 1]} />}
            {/* End of the stage label area. */}
            </div>
            {/* The step name and its detail line. */}
            <div className="sm:pr-3 sm:mt-2 min-w-0">
              {/* The step name; faded while it has not been reached. */}
              <p className={`text-xs font-semibold ${stage.state === 'pending' || stage.state === 'skipped' ? 'text-slate-400' : 'text-slate-700'}`}>
                {/* The name of the stage. */}
                {stage.label}
              {/* End of the stage name. */}
              </p>
              {/* The detail line, shown only when the step has one. */}
              {stage.detail && <p className="text-[11px] text-slate-500 mt-0.5 leading-snug break-words">{stage.detail}</p>}
            {/* End of the stage text area. */}
            </div>
          {/* End of this stage's list item. */}
          </li>
        ))}
      {/* End of the stage list. */}
      </ol>

      {/* The progress bar and the sentence under it. */}
      <div className="space-y-1.5">
        {/* The bar track, with the accessibility role of a progress bar. */}
        <div className="h-2 rounded-full bg-slate-100 overflow-hidden" role="progressbar"
             // The progress bar's accessible range and current value, shown only when measurable.
             aria-valuemin={0} aria-valuemax={100} aria-valuenow={measurable ? progress!.percent : undefined}>
          {/* Choose the bar's look: exact width, a moving stripe while working, or a final colour. */}
          {measurable ? (
            // Exact progress: the fill width is the percentage done.
            <div className="h-full rounded-full bg-blue-600 transition-[width] duration-700 ease-out" style={{ width: `${progress!.percent}%` }} />
          // When a stage is running, the running message is shown.
          ) : active ? (
            // Working without exact numbers: a moving stripe.
            <div className="h-full w-full progress-indeterminate opacity-80" />
          // When the batch is finished, a note is shown.
          ) : batch ? (
            // Finished: green when completed, amber when partly done, red otherwise.
            <div className={`h-full w-full ${batch.status === 'completed' ? 'bg-green-500' : batch.status === 'partially_analyzed' ? 'bg-amber-500' : 'bg-red-500'}`} />
          // Otherwise nothing is shown.
          ) : null}
        {/* End of the progress bar area. */}
        </div>
        {/* The sentence under the bar: exact counts, a working message, the error, or a start prompt. */}
        <p className="text-xs text-slate-500">
          {/* The summary sentence under the bar. */}
          {measurable
            // When the counts are known, show them as engines analysed and remaining.
            ? `${progress!.done.toLocaleString('en-GB')} of ${countLabel(progress!.total, 'engine')} analysed · ${progress!.remaining.toLocaleString('en-GB')} remaining`
            // Otherwise, while processing, show the running step.
            : active ? `${current?.label ?? 'Processing'}… the exact progress is shown once engines are being analysed.`
              // Otherwise show the error or the finished note.
              : batch?.errorSummary ?? (batch ? 'Processing finished.' : 'Choose a CSV file to start.')}
        {/* End of the summary sentence. */}
        </p>
      {/* End of the progress panel's body. */}
      </div>

      {/* The action buttons, shown only when the batch has finished and an action is available. */}
      {batch && !active && (onViewDetails || (onRetry && batch.failedEngines > 0)) && (
        // The row of buttons.
        <div className="flex flex-wrap items-center gap-2 pt-1">
          {/* The button to open the details. */}
          {onViewDetails && (
            // The button that opens the batch's details.
            <button onClick={onViewDetails} className="text-xs font-medium px-3 py-1.5 rounded border border-slate-200 text-slate-700 hover:bg-slate-50">
              {/* The label of the details button. */}
              View batch details
            {/* End of the details button. */}
            </button>
          )}
          {/* The retry button, shown when some engine analyses failed. */}
          {onRetry && batch.failedEngines > 0 && (
            // The retry button, disabled while a retry is running.
            <button onClick={onRetry} disabled={retrying}
                    // The retry button's style and colour, and the disabled look.
                    className="flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded text-white disabled:opacity-60" style={{ backgroundColor: '#1d4ed8' }}>
              {/* The rotating icon, spinning while the retry is being sent. */}
              <RotateCw size={12} className={retrying ? 'animate-spin' : ''} /> Retry {batch.failedEngines} failed {batch.failedEngines === 1 ? 'analysis' : 'analyses'}
            {/* End of the retry button. */}
            </button>
          )}
        {/* End of the button row. */}
        </div>
      )}
    {/* End of the progress section. */}
    </section>
  );
}
