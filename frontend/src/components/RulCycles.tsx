// The estimated remaining useful life (RUL) in a table cell: the whole number of flight cycles, then the unit in lighter
// text, "1 cycle" or "42 cycles". The engine list, the attention list and the analysis history all show it this way.

// The noun in the form a count needs.
import { pluralize } from '../lib/format';

/** The remaining life rounded to whole flight cycles, followed by "cycle" or "cycles". */
export default function RulCycles({ rul }: { rul: number }) {
  // The whole number of cycles shown (a half rounds up, as in every other place AeroGuard shows a whole number).
  const cycles = Math.round(rul);
  // The number, then the unit in lighter grey.
  return <>{cycles} <span className="text-slate-400">{pluralize(cycles, 'cycle')}</span></>;
}
