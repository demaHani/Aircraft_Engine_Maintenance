// A coloured label for a risk level: Low (green), Medium (amber), High (orange), Critical (red).
// It keeps the colours and sizes the same in tables, summaries and engine details.

// The RiskLevel type (the four risk words).
import type { RiskLevel } from '../types';

// The inputs: the risk to show (or nothing) and an optional size.
interface Props {
  risk: RiskLevel | null | undefined; // null or missing means the engine has no risk yet
  size?: 'sm' | 'md' | 'lg'; // small, medium (default) or large
}

// The colour classes for each risk level (background, text and border).
const RISK_STYLES: Record<RiskLevel, string> = {
  // Critical is red.
  Critical: 'bg-red-50 text-red-700 border border-red-200',
  // High is orange.
  High: 'bg-orange-50 text-orange-700 border border-orange-200',
  // Medium is amber.
  Medium: 'bg-amber-50 text-amber-700 border border-amber-200',
  // Low is green.
  Low: 'bg-green-50 text-green-700 border border-green-200',
};

// The text size and padding for each size option.
const SIZE_STYLES = {
  // Small label.
  sm: 'text-[10px] px-1.5 py-0.5 font-semibold tracking-wide',
  // Medium label (the default).
  md: 'text-xs px-2 py-0.5 font-semibold tracking-wide',
  // Large label.
  lg: 'text-sm px-3 py-1 font-semibold tracking-wide',
};

// An engine that has never been assessed has no risk yet, which is shown as a neutral "Not assessed" label (the
// wording the engine list and the dashboard use too).
export default function RiskBadge({ risk, size = 'md' }: Props) {
  // Use the colour for the risk, or a neutral grey when there is no risk.
  const style = risk ? RISK_STYLES[risk] : 'bg-slate-50 text-slate-500 border border-slate-200';
  // The label, uppercase, with the chosen colour and size.
  return (
    // The label, uppercase, with the chosen colour and size.
    <span className={`inline-flex items-center rounded uppercase ${style} ${SIZE_STYLES[size]}`}>
      {/* The risk word, or "Not assessed" when there is none. */}
      {risk ?? 'Not assessed'}
    {/* End of the risk label. */}
    </span>
  );
}
