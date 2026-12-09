// Engine-list rules shared by the fleet pages: the search, the risk filter, the counts per risk level and the table
// order. They are plain functions on the engines the backend sends (see types.ts), so tests check them without a page.
//
// An engine id is its dataset and its unit number, for example FD002_103 (backend/app/domain/engines.py). Searching the
// id therefore also finds every engine of one dataset ("FD002") or every engine with one unit number ("103").

// The engine and risk-level types.
import type { Engine, RiskLevel } from '../types';
// The ranking of the risk levels, most urgent first.
import { RISK_ORDER } from './format';

// A risk filter: one risk level, or "All" for every engine.
export type RiskFilter = RiskLevel | 'All';

// The filters of an engine list.
export interface EngineFilters {
  search: string; // the text typed in the search box, as typed
  risk: RiskFilter; // the risk level shown, or "All"
}

// No filter: the list shows every engine.
export const NO_FILTERS: EngineFilters = { search: '', risk: 'All' };

// The risk filters in the order of the filter buttons.
export const RISK_FILTERS: readonly RiskFilter[] = ['All', 'Low', 'Medium', 'High', 'Critical'];

// The columns an engine table can be sorted by.
export type SortKey = 'id' | 'risk' | 'health' | 'rul';

// The search text in the form of an engine id: trimmed, in lower case, and with spaces or hyphens read as the id's
// underscore, so "fd002 103" and "FD002-103" both find FD002_103.
export function normalizeSearch(search: string): string {
  // Trim, lower the case, then turn each run of spaces or hyphens into one underscore.
  return search.trim().toLowerCase().replace(/[\s-]+/g, '_');
}

// Where the search text appears in a text such as an engine id, as [start, end) positions, or null when it does not
// appear or nothing was typed. The pages use it to highlight why an engine was found.
export function findMatch(text: string, search: string): [number, number] | null {
  // The text to look for.
  const needle = normalizeSearch(search);
  // The position of the first match, or -1 when there is none or nothing to look for.
  const start = needle === '' ? -1 : text.toLowerCase().indexOf(needle);
  // The matching range, or null.
  return start < 0 ? null : [start, start + needle.length];
}

// True when the engine id contains the normalised search text. Every id contains the empty text, so an empty search
// keeps every engine.
function idContains(engine: Engine, needle: string): boolean {
  // Compare in lower case, as the search text is.
  return engine.id.toLowerCase().includes(needle);
}

// The engines that pass both filters: the id contains the search text, and the latest assessment has the chosen risk
// level. "All" also keeps the engines that have not been assessed yet.
export function filterEngines(engines: Engine[], { search, risk }: EngineFilters): Engine[] {
  // The search text in id form.
  const needle = normalizeSearch(search);
  // Keep the engines that pass the search and the risk filter.
  return engines.filter(engine => idContains(engine, needle) && (risk === 'All' || engine.analysis?.risk === risk));
}

// Compares engine ids with their numbers read as numbers, so FD001_2 comes before FD001_10.
function compareIds(a: Engine, b: Engine): number {
  // localeCompare with numeric: true compares "2" and "10" as numbers.
  return a.id.localeCompare(b.id, undefined, { numeric: true });
}

// How well an id matches the search text, best first: 0 the exact id; 1 the exact unit number, so typing 58 puts
// engine 58 of every dataset first; 2 an id that starts with the text; 3 the text elsewhere in the id.
function matchQuality(engine: Engine, needle: string): number {
  // The id in lower case, as the search text is.
  const id = engine.id.toLowerCase();
  // The exact id.
  if (id === needle) return 0;
  // The exact unit number.
  if (String(engine.engineNumber) === needle) return 1;
  // The start of the id, or anywhere else in it.
  return id.startsWith(needle) ? 2 : 3;
}

// The engines whose id contains the search text, best matches first and equal matches in id order; none when nothing
// is typed. These are the same engines the All Engines tab lists for that search.
export function searchEngines(engines: Engine[], search: string): Engine[] {
  // The search text in id form.
  const needle = normalizeSearch(search);
  // Nothing typed: no suggestions.
  if (needle === '') return [];
  // Keep the matching engines (filter makes a new list), then sort them by match quality and then by id.
  return engines.filter(engine => idContains(engine, needle))
    // The better match first; for equal matches, the id order decides.
    .sort((a, b) => matchQuality(a, needle) - matchQuality(b, needle) || compareIds(a, b));
}

// How many engines each filter button stands for: the whole fleet for "All", and the assessed engines of each level.
export function countByRisk(engines: Engine[]): Record<RiskFilter, number> {
  // Every count starts at zero, except "All".
  const counts: Record<RiskFilter, number> = { All: engines.length, Low: 0, Medium: 0, High: 0, Critical: 0 };
  // Add one to the risk level of each assessed engine.
  for (const engine of engines) if (engine.analysis) counts[engine.analysis.risk] += 1;
  // The finished counts.
  return counts;
}

// Compares two numbers that may be missing (an engine not assessed yet has none). A missing number ties here, because
// sortEngines places the engines without an assessment itself.
function compareOptional(a: number | undefined, b: number | undefined): number {
  // A missing value cannot be compared by size.
  if (a === undefined || b === undefined) return 0;
  // Two numbers: the smaller one first.
  return a - b;
}

// How each column compares two engines.
const COMPARE: Record<SortKey, (a: Engine, b: Engine) => number> = {
  // The id, numbers counted as numbers.
  id: compareIds,
  // The risk level, Critical first.
  risk: (a, b) => compareOptional(a.analysis ? RISK_ORDER[a.analysis.risk] : undefined,
    // The other engine's rank.
    b.analysis ? RISK_ORDER[b.analysis.risk] : undefined),
  // The Health Score, lowest (least healthy) first.
  health: (a, b) => compareOptional(a.analysis?.healthScore, b.analysis?.healthScore),
  // The estimated remaining useful life, fewest flight cycles first.
  rul: (a, b) => compareOptional(a.analysis?.rul, b.analysis?.rul),
};

// The urgency order of the fleet, which also breaks ties in every other order: risk level, then remaining life, then id.
const URGENCY: readonly SortKey[] = ['risk', 'rul', 'id'];

// The engines sorted by one column, ties broken in urgency order; descending reverses the order of the values. An
// engine without an assessment has no risk, Health Score or RUL, so in those columns it comes last in both directions,
// as a blank cell does in a spreadsheet. The result is a new list; the given one is not changed.
export function sortEngines(engines: Engine[], key: SortKey, ascending: boolean): Engine[] {
  // The chosen column first, then the urgency columns that are not the chosen one.
  const columns = [key, ...URGENCY.filter(column => column !== key)];
  // +1 keeps the order, -1 reverses it.
  const direction = ascending ? 1 : -1;
  // Sort a copy: the first column that tells two engines apart decides their order.
  return [...engines].sort((a, b) => {
    // In an assessment column, an engine without an assessment goes after every assessed engine, whatever the direction.
    if (key !== 'id' && (a.analysis === null) !== (b.analysis === null)) return a.analysis === null ? 1 : -1;
    // Try the columns in turn.
    for (const column of columns) {
      // The comparison on this column.
      const difference = COMPARE[column](a, b);
      // The first difference decides.
      if (difference !== 0) return direction * difference;
    }
    // Two engines with the same id are the same engine.
    return 0;
  });
}
