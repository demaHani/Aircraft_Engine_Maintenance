// Shows how current an engine's information is: the newest cycle recorded, when AeroGuard received the newest data,
// and when the latest successful assessment was made. These three moments are never mixed up.
// The "newer data not assessed yet" warning appears when assessment === 'outdated' (decided by the backend).

// The warning icon used by the outdated notice.
import { AlertTriangle } from 'lucide-react';
// The time formatter, the types, the status badge and the tone type.
import { formatTimestamp } from '../lib/format';
// The types of the analysis, the assessment state, the data receipt, the engine and the role.
import type { Analysis, AssessmentState, DataReceipt, Engine, Role } from '../types';
// The badge that shows the assessment state.
import StatusBadge from './StatusBadge';
// The type of the tone colour used by the badge.
import type { Tone } from '../lib/batches';

// The label and colour of each assessment state.
const STATES: Record<AssessmentState, { label: string; tone: Tone }> = {
  // Up to date: green.
  current: { label: 'Assessment current', tone: 'success' },
  // Newer data not yet assessed: amber.
  outdated: { label: 'New data not yet assessed', tone: 'warning' },
  // Nothing assessed yet: grey.
  none: { label: 'Not assessed yet', tone: 'neutral' },
};

// A coloured badge for an assessment state.
export function AssessmentBadge({ state }: { state: AssessmentState }) {
  // The badge takes its text and colour from the state table.
  return <StatusBadge label={STATES[state].label} tone={STATES[state].tone} />;
}

/** "data up to Batch B-014": the newest data an assessment includes. */
export function dataBasis(analysis: Analysis): string {
  // A batch id gives the batch text; an assessment without one predates batch tracking.
  return analysis.batchId ? `data up to Batch ${analysis.batchId}` : 'data recorded before batch tracking';
}

// Describes when the newest data was received and in which batch.
export function receiptText(latestData: DataReceipt | null): string {
  // With a receipt: the time and batch; without one: it predates batch tracking.
  return latestData ? `${formatTimestamp(latestData.receivedAt)} · Batch ${latestData.batchId}` : 'Recorded before batch tracking';
}

// The three facts about freshness, shown as label and value pairs.
export function FreshnessFacts({ engine }: { engine: Engine }) {
  // The facts list: each entry is a label and its value.
  const facts = [
    // The newest flight cycle, or a dash when there is none.
    ['Latest available cycle', engine.currentCycle !== null ? String(engine.currentCycle) : '—'],
    // When the newest data arrived, or that there is no data yet.
    ['Latest data received', engine.currentCycle !== null ? receiptText(engine.latestData) : 'No data yet'],
    // When the last successful analysis was made and what data it used, or that none exists.
    ['Latest successful analysis', engine.analysis
      // The timestamp and basis of the analysis, or a note that there is none yet.
      ? `${formatTimestamp(engine.analysis.timestamp)} · ${dataBasis(engine.analysis)}` : 'None yet'],
  ];
  // Show the facts in a wrapping row.
  return (
    // The row of facts.
    <dl className="flex flex-wrap gap-x-6 gap-y-1 mt-2">
      {/* One label-value pair per fact. */}
      {facts.map(([label, value]) => (
        // One pair, keyed by its label.
        <div key={label} className="text-xs">
          {/* The label, in light grey. */}
          <dt className="inline text-slate-400">{label}: </dt>
          {/* The value, in monospace. */}
          <dd className="inline font-mono text-slate-700">{value}</dd>
        {/* End of the data-receipt row. */}
        </div>
      ))}
    {/* End of the details list. */}
    </dl>
  );
}

// What the person reading the notice can do about new data that is not assessed yet: supervisors retry batches and
// re-run analyses, engineers re-run analyses, and administrators only read.
const NEXT_STEP: Record<Role, string> = {
  // Supervisors may do both.
  supervisor: 'Retry the batch or re-run the analysis to assess the new data.',
  // Engineers re-run single-engine analyses; batches belong to supervisors.
  engineer: 'Re-run the analysis to assess the new data.',
  // Administrators review read-only.
  admin: 'A supervisor can retry the batch, and an engineer or a supervisor can re-run the analysis.',
};

/** Shown when newer data arrived than the latest successful assessment includes. */
export function OutdatedNotice({ engine, role }: { engine: Engine; role: Role }) {
  // Show nothing unless the assessment is outdated and both the analysis and the receipt exist.
  if (engine.assessment !== 'outdated' || !engine.analysis || !engine.latestData) return null;
  // The amber notice box, explaining what is and is not assessed.
  return (
    // The notice: a light amber box announced to screen readers.
    <div className="mt-3 p-3 rounded border border-amber-200 bg-amber-50 text-xs text-amber-900 flex items-start gap-2" role="status">
      {/* The warning icon at the start. */}
      <AlertTriangle size={14} className="flex-shrink-0 mt-0.5 text-amber-600" />
      {/* The explanation text. */}
      <p>
        {/* The explanation that new data is waiting for an assessment. */}
        New data arrived in Batch {engine.latestData.batchId} ({formatTimestamp(engine.latestData.receivedAt)}) but no successful
        {/* The explanation, continued: the batch and the time of the results shown. */}
        assessment includes it yet. The results below are from {formatTimestamp(engine.analysis.timestamp)} and are based on{' '}
        {/* The explanation, continued: what this person can do next. */}
        {dataBasis(engine.analysis)}. {NEXT_STEP[role]}
      {/* End of the explanation paragraph. */}
      </p>
    {/* End of the box. */}
    </div>
  );
}
