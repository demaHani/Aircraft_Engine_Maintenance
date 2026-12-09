// Display helpers shared by the screens: risk colours, date and time text, counts with their nouns, file sizes, dataset
// labels, and sensor statistics.

// Imports the RiskLevel type (a union of the four risk words); the leading .. goes up from lib/ to src/.
import type { RiskLevel } from '../types';

// Ranking used to sort risks from most to least urgent (Critical first); fleet and supervisor views share it.
export const RISK_ORDER: Record<RiskLevel, number> = { Critical: 0, High: 1, Medium: 2, Low: 3 };

// The colour of each risk level: green, amber, orange and red. The risk distribution and every Health Score use it. A
// Health Score takes the colour of its band (Analysis.healthBand): the risk level the score alone points to under the
// backend's risk rules, so a score's colour always agrees with those rules (75 is amber, because below 80 is Medium).
export const RISK_COLORS: Record<RiskLevel, string> = { Low: '#16a34a', Medium: '#d97706', High: '#ea580c', Critical: '#dc2626' };

// A date formatter: day, short month and year in British English, e.g. "22 Aug 2026".
const DATE = new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
// A time formatter: hours and minutes on a 24-hour clock, e.g. "13:41".
const TIME = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', hour12: false });

/** "22 Aug 2026 · 13:41" in the viewer's time zone. */
export function formatTimestamp(iso: string | null | undefined, empty = '—'): string {
  // No timestamp at all: show the placeholder text.
  if (!iso) return empty;
  // Turn the ISO text into a date object (the browser converts UTC to local time when it displays).
  const d = new Date(iso);
  // An invalid date shows the placeholder; a valid one shows date, a middle dot, and time.
  return Number.isNaN(d.getTime()) ? empty : `${DATE.format(d)} · ${TIME.format(d)}`;
}

/** "22 Aug 2026" for calendar dates such as a maintenance date (YYYY-MM-DD). */
export function formatDate(value: string): string {
  // Add a midnight time so the date is read as a calendar day, not shifted by a time zone.
  const d = new Date(`${value}T00:00:00`);
  // An invalid date is shown as the raw text; a valid one is formatted.
  return Number.isNaN(d.getTime()) ? value : DATE.format(d);
}

// The noun for a count: "engine" for exactly one, "engines" otherwise (pass the plural when it is not the noun plus "s").
export function pluralize(count: number, noun: string, plural = `${noun}s`): string {
  // Only exactly one takes the singular; zero and every other count take the plural.
  return count === 1 ? noun : plural;
}

// A count with its noun: "1 engine", "1,200 valid rows" (with British thousands separators).
export function countLabel(count: number, noun: string, plural?: string): string {
  // The formatted number, a space, and the noun in the form the count needs.
  return `${count.toLocaleString('en-GB')} ${pluralize(count, noun, plural)}`;
}

// Shows a file size as megabytes, or as kilobytes for smaller files.
export function formatBytes(bytes: number): string {
  // At least one megabyte: show one decimal place in MB.
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  // Smaller files: whole kilobytes, at least 1.
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

// The dataset with how many operating conditions it has, e.g. "FD002 · 6 operating conditions". An operating condition
// is one flight condition (altitude, Mach number and TRA): FD001 and FD003 have one (sea level), FD002 and FD004 six.
export function datasetLabel(dataset: string, operatingConditions: number): string {
  // The dataset name, then the counted conditions.
  return `${dataset} · ${countLabel(operatingConditions, 'operating condition')}`;
}

/** Latest value and its % change against the value `windowSize` readings earlier (telemetry chart header). */
export function computeSensorStats(values: number[], windowSize = 5) {
  // With fewer than two readings there is no change to measure; the latest value (or 0) is returned with 0% change.
  if (values.length < 2) return { current: values[values.length - 1] ?? 0, changePct: 0 };
  // The newest reading.
  const current = values[values.length - 1];
  // The reading `windowSize` steps back, but never before the first reading.
  const prev = values[Math.max(0, values.length - 1 - windowSize)];
  // The percentage change, or 0 when the earlier value is zero (to avoid dividing by zero).
  const changePct = prev !== 0 ? ((current - prev) / Math.abs(prev)) * 100 : 0;
  // Return both the latest value and the change.
  return { current, changePct };
}
