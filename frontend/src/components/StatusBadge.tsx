// A small coloured pill with a dot, used for batch and engine-result statuses. The colour comes from a "tone" (lib/batches.ts).
// live=true makes the dot pulse while work is still running.

// The Tone type: the colour family a status belongs to (neutral, info, success, warning or danger).
import type { Tone } from '../lib/batches';

// The pill colours for each tone (background, text and border).
const TONE_STYLES: Record<Tone, string> = {
  // Grey for neutral states.
  neutral: 'bg-slate-50 text-slate-600 border-slate-200',
  // Blue for information.
  info: 'bg-blue-50 text-blue-700 border-blue-200',
  // Green for success.
  success: 'bg-green-50 text-green-700 border-green-200',
  // Amber for warnings.
  warning: 'bg-amber-50 text-amber-800 border-amber-200',
  // Red for problems.
  danger: 'bg-red-50 text-red-700 border-red-200',
};

// The colour of the small dot for each tone.
const DOT_STYLES: Record<Tone, string> = {
  // Each tone's dot colour, listed on one line.
  neutral: 'bg-slate-400', info: 'bg-blue-500', success: 'bg-green-500', warning: 'bg-amber-500', danger: 'bg-red-500',
};

/** A small labelled status pill; `live` adds a pulsing dot for work that is still in progress. */
export default function StatusBadge({ label, tone, live = false }: { label: string; tone: Tone; live?: boolean }) {
  // The pill: a dot, then the label, in the tone's colours.
  return (
    // The outer pill, with the tone's colours.
    <span className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap ${TONE_STYLES[tone]}`}>
      {/* The wrapper that holds the dot and its pulse. */}
      <span className="relative flex h-1.5 w-1.5">
        {/* The pulsing ring is drawn only when the status is live. */}
        {live && <span className={`absolute inline-flex h-full w-full rounded-full opacity-60 animate-ping ${DOT_STYLES[tone]}`} />}
        {/* The solid dot itself. */}
        <span className={`relative inline-flex h-1.5 w-1.5 rounded-full ${DOT_STYLES[tone]}`} />
      {/* End of the status label. */}
      </span>
      {/* The status text. */}
      {label}
    {/* End of the badge. */}
    </span>
  );
}
