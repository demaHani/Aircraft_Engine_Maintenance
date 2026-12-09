// The engine list shared by the engineers' Fleet page and the All Engines tab of the Fleet Overview: a search box, one
// filter button per risk level, a table sorted by the clicked column, and pages of 50 engines. Clicking a row opens the
// engine through App (only the engine id is passed back).
// The page that shows the list owns the filters (the search text and the risk level). The Fleet Overview can therefore
// set them from its risk distribution bar or its search, and App keeps them while an engine's page is open.

// The React tools: effects, memoised values and state.
import { useEffect, useMemo, useState } from 'react';
// The icons: search, sort arrows, chevron, and close.
import { ArrowUpDown, ChevronRight, Search, X } from 'lucide-react';
// The engine type.
import type { Engine } from '../types';
// The list rules: the filters, the counts per risk level and the sort order.
import { countByRisk, filterEngines, NO_FILTERS, RISK_FILTERS, sortEngines } from '../lib/engines';
// The types of the filters and of the sortable columns.
import type { EngineFilters, SortKey } from '../lib/engines';
// The formatters and the risk colours (a Health Score takes the colour of its band).
import { countLabel, datasetLabel, formatTimestamp, RISK_COLORS } from '../lib/format';
// The risk badge.
import RiskBadge from './RiskBadge';
// The badge for engines with new data.
import NewDataPill from './NewDataPill';
// The remaining life with "cycle" or "cycles".
import RulCycles from './RulCycles';
// The pager and its page size.
import Pager, { PAGE_SIZE } from './Pager';
// The engine id with the searched part highlighted.
import SearchHighlight from './SearchHighlight';

// The inputs: the fleet, the filters with the function that changes them, and the function that opens an engine.
interface Props {
  engines: Engine[]; // the whole fleet, as the backend sent it
  filters: EngineFilters; // the search text and the risk level now applied
  onFiltersChange: (filters: EngineFilters) => void; // called with the new filters when the person changes one
  onSelectEngine: (id: string) => void; // opens the chosen engine's details
}

// The current order of the table: the column and the direction.
interface SortOrder {
  key: SortKey; // the column the table is sorted by
  ascending: boolean; // true for ascending, false for descending
}

// The engine list. Search and risk filters apply first; the sort then orders only the engines that remain.
export default function EngineTable({ engines, filters, onFiltersChange, onSelectEngine }: Props) {
  // The page of the table being shown (zero-based).
  const [page, setPage] = useState(0);
  // The order of the table; it starts with the most urgent risk first.
  const [sort, setSort] = useState<SortOrder>({ key: 'risk', ascending: true });
  // The engines that pass the filters, in the chosen order.
  const shown = useMemo(() => sortEngines(filterEngines(engines, filters), sort.key, sort.ascending), [engines, filters, sort]);
  // The filter-button totals describe the whole fleet, not the search results, so every category stays visible.
  const counts = useMemo(() => countByRisk(engines), [engines]);
  // True when a search text or a risk level is applied.
  const filtered = filters.search !== '' || filters.risk !== 'All';

  // Go back to the first page whenever the search, the risk filter or the order changes.
  useEffect(() => setPage(0), [filters.search, filters.risk, sort]);
  // The rows of the current page.
  const visible = shown.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  // Clicking a column heading: the same column flips the order; a new column sorts ascending.
  const handleSort = (key: SortKey) => setSort(current => ({ key, ascending: current.key === key ? !current.ascending : true }));
  // Changes the search text and keeps the risk filter.
  const setSearch = (search: string) => onFiltersChange({ ...filters, search });
  // Removes both filters.
  const clearFilters = () => onFiltersChange(NO_FILTERS);

  // The list: the toolbar, the table (or the message when nothing matches), and the pager.
  return (
    // The column that fills the space the page gives it.
    <div className="flex flex-col flex-1 min-h-0">
      {/* The toolbar row with the search box, the filter buttons and the count. */}
      <div className="px-6 py-4 border-b border-slate-200 bg-white flex flex-wrap items-center gap-3">
        {/* The search box with its icon and clear button. */}
        <div className="relative flex-1 min-w-[200px] max-w-xs">
          {/* The search icon inside the box. */}
          <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
          {/* The text input; the list follows every key typed. */}
          <input
            // The search box's type.
            type="text"
            // The name screen readers announce.
            aria-label="Search engines"
            // The search box's current value.
            value={filters.search}
            // Update the search text as the person types.
            onChange={event => setSearch(event.target.value)}
            // Escape clears the search text.
            onKeyDown={event => { if (event.key === 'Escape') setSearch(''); }}
            // The hint shown inside the empty search box.
            placeholder="Search engine ID or dataset…"
            // The search box's style, including the focus ring.
            className="w-full border border-slate-200 rounded pl-8 pr-7 py-1.5 text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          // End of the search box's attributes.
          />
          {/* The clear button, shown only when something is typed. */}
          {filters.search && (
            // The button that clears the search text.
            <button type="button" onClick={() => setSearch('')} aria-label="Clear the search" className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600">
              {/* The clear icon. */}
              <X size={12} />
            {/* End of the clear button. */}
            </button>
          )}
        {/* End of the search area. */}
        </div>

        {/* The risk filter buttons, each with its count; aria-pressed tells screen readers which one is on. */}
        <div className="flex items-center gap-1.5 flex-wrap">
          {/* One filter button for each risk level, with All first. */}
          {RISK_FILTERS.map(risk => (
            // One filter button; the chosen one is filled blue.
            <button
              // The key for this filter button.
              key={risk}
              // A plain button, not a form submit.
              type="button"
              // Show only this risk level when clicked, keeping the search text.
              onClick={() => onFiltersChange({ ...filters, risk })}
              // True for the filter that is on.
              aria-pressed={filters.risk === risk}
              // The button's layout and colours.
              className={`px-2.5 py-1 rounded text-xs font-medium transition-colors ${
                // The chosen button is blue; the others are outlined.
                filters.risk === risk ? 'bg-blue-600 text-white' : 'border border-slate-200 text-slate-600 hover:bg-slate-50'
              }`}
            // End of the filter button's attributes.
            >
              {/* The filter label and the number of engines at that level. */}
              {risk} <span className="opacity-70">({counts[risk]})</span>
            {/* End of the filter button. */}
            </button>
          ))}
        {/* End of the filter row. */}
        </div>

        {/* A button that clears the search and the filter, shown only when either is set. */}
        {filtered && (
          // The button that clears all filters.
          <button type="button" onClick={clearFilters} className="text-xs text-slate-500 hover:text-slate-700 flex items-center gap-1">
            {/* The clear icon and the label. */}
            <X size={12} /> Clear filters
          {/* End of the clear button. */}
          </button>
        )}

        {/* How many engines the list shows, out of the whole fleet when a filter is on. */}
        <span className="ml-auto text-xs text-slate-500">{filtered ? `${shown.length} of ${countLabel(engines.length, 'engine')}` : countLabel(engines.length, 'engine')}</span>
      {/* End of the toolbar. */}
      </div>

      {/* The scrollable area holding the table, or the message when nothing matches. */}
      <div className="flex-1 overflow-auto">
        {/* When no engine matches, show the message; otherwise show the table. */}
        {shown.length === 0 ? (
          // No engine matches the filters: an icon, a message and a clear button.
          <div className="flex flex-col items-center justify-center h-full py-16 text-center">
            {/* The search icon in the message. */}
            <Search size={32} className="text-slate-300 mb-3" />
            {/* The message text. */}
            <p className="text-sm text-slate-500 font-medium">No engines match your filters</p>
            {/* The button that clears all filters from the message. */}
            <button type="button" onClick={clearFilters} className="mt-3 text-xs text-blue-600 hover:text-blue-700">
              {/* The button label. */}
              Clear all filters
            {/* End of the button. */}
            </button>
          {/* End of the message box. */}
          </div>
        // Otherwise show the table of engines.
        ) : (
          // The table of engines; its heading stays visible while scrolling.
          <table className="w-full text-sm">
            {/* The column headings; the sortable ones are buttons. */}
            <thead className="sticky top-0 bg-white z-10">
              {/* The header row of the engine table. */}
              <tr className="border-b border-slate-200">
                {/* The engine id column, sortable; it lines up with the page edge. */}
                <SortHeader label="Engine ID" column="id" sort={sort} onSort={handleSort} edge />
                {/* The dataset column, not sortable. */}
                <th className="text-left px-4 py-2.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">Dataset</th>
                {/* The risk column, sortable. */}
                <SortHeader label="Risk" column="risk" sort={sort} onSort={handleSort} />
                {/* The Health Score column, sortable. */}
                <SortHeader label="Health" column="health" sort={sort} onSort={handleSort} />
                {/* The remaining-life column, sortable. */}
                <SortHeader label="Est. RUL" column="rul" sort={sort} onSort={handleSort} />
                {/* The latest assessment column, not sortable. */}
                <th className="text-left px-4 py-2.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">Latest Assessment</th>
                {/* An empty column for the arrow. */}
                <th className="px-4 py-2.5" />
              {/* End of the header row. */}
              </tr>
            {/* End of the table header. */}
            </thead>
            {/* One row per visible engine; clicking it opens the engine. */}
            <tbody className="divide-y divide-slate-100">
              {/* One table row for each engine shown on this page. */}
              {visible.map(engine => (
                // The row; it highlights on hover and the arrow darkens.
                <tr
                  // The key for this row.
                  key={engine.id}
                  // Open the engine's page when the row is clicked.
                  onClick={() => onSelectEngine(engine.id)}
                  // The row's hover colour and pointer.
                  className="hover:bg-slate-50 cursor-pointer transition-colors group"
                // End of the row's attributes.
                >
                  {/* The engine id and its type. */}
                  <td className="px-6 py-3">
                    {/* The engine identifier, with the searched part highlighted. */}
                    <span className="font-mono font-semibold text-slate-800 text-sm"><SearchHighlight text={engine.id} search={filters.search} /></span>
                    {/* The engine's type. */}
                    <p className="text-[11px] text-slate-400 mt-0.5">{engine.type}</p>
                  {/* End of the engine cell. */}
                  </td>
                  {/* The dataset with its operating conditions. */}
                  <td className="px-4 py-3 text-xs text-slate-600">{datasetLabel(engine.dataset, engine.operatingConditions)}</td>
                  {/* The risk badge. */}
                  <td className="px-4 py-3">
                    {/* The engine's risk badge. */}
                    <RiskBadge risk={engine.analysis?.risk} size="sm" />
                  {/* End of the risk cell. */}
                  </td>
                  {/* The Health Score bar and number, or a dash when not assessed. */}
                  <td className="px-4 py-3">
                    {/* The health bar and its value, when an assessment exists. */}
                    {engine.analysis ? (
                      // The bar and the number side by side.
                      <div className="flex items-center gap-2">
                        {/* The track of the bar. */}
                        <div className="w-20 h-1.5 rounded-full bg-slate-100 overflow-hidden">
                          {/* The filled part: as wide as the score, in the score's colour. */}
                          <div
                            // The bar's fill: rounded, animated on change.
                            className="h-full rounded-full transition-all"
                            // The bar's width follows the score; its colour is that of the score's band.
                            style={{ width: `${engine.analysis.healthScore}%`, backgroundColor: RISK_COLORS[engine.analysis.healthBand] }}
                          // End of the bar's attributes.
                          />
                        {/* End of the bar track. */}
                        </div>
                        {/* The rounded score, out of 100 as everywhere else. */}
                        <span className="font-mono text-xs text-slate-700">{Math.round(engine.analysis.healthScore)}/100</span>
                      {/* End of the bar and number. */}
                      </div>
                    // The dash shown when the engine has no assessment.
                    ) : <span className="text-xs text-slate-400">—</span>}
                  {/* End of the health cell. */}
                  </td>
                  {/* The remaining life in cycles, or a dash. */}
                  <td className="px-4 py-3 font-mono text-xs text-slate-700">
                    {/* The remaining life in flight cycles ("1 cycle", "42 cycles"), or a dash when not assessed. */}
                    {engine.analysis ? <RulCycles rul={engine.analysis.rul} /> : '—'}
                  {/* End of the remaining life cell. */}
                  </td>
                  {/* When it was assessed, and the new-data tag when newer data is not yet assessed. */}
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {/* When the assessment was saved, or Not assessed. */}
                    {formatTimestamp(engine.analysis?.timestamp, 'Not assessed')}
                    {/* The new-data tag when the newest data is not yet assessed. */}
                    {engine.assessment === 'outdated' && <NewDataPill />}
                  {/* End of the assessment cell. */}
                  </td>
                  {/* The arrow that shows the row opens. It is a button, so keyboard users reach it with Tab and open the
                      engine with Enter; its click reaches the row's handler. */}
                  <td className="px-4 py-3 text-right">
                    {/* The open button, named for screen readers. */}
                    <button type="button" aria-label={`Open engine ${engine.id}`} className="rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500">
                      {/* The arrow icon. */}
                      <ChevronRight size={14} className="text-slate-300 group-hover:text-slate-500 transition-colors inline" />
                    {/* End of the open button. */}
                    </button>
                  {/* End of the arrow cell. */}
                  </td>
                {/* End of the engine row. */}
                </tr>
              ))}
            {/* End of the table body. */}
            </tbody>
          {/* End of the table. */}
          </table>
        )}
      {/* End of the scrollable area. */}
      </div>
      {/* The page controls at the bottom. */}
      <Pager page={page} total={shown.length} onPage={setPage} />
    {/* End of the list. */}
    </div>
  );
}

// The inputs of a sortable column heading.
interface SortHeaderProps {
  label: string; // the heading text
  column: SortKey; // the column this heading sorts by
  sort: SortOrder; // the table's current order
  onSort: (column: SortKey) => void; // called when the heading is clicked
  edge?: boolean; // true for the first column, which lines up with the page edge (wider padding)
}

// A column heading that sorts the table when clicked. It is a button, so the keyboard reaches it, and aria-sort tells
// screen readers the current order.
function SortHeader({ label, column, sort, onSort, edge = false }: SortHeaderProps) {
  // True when the table is sorted by this column.
  const active = sort.key === column;
  // The heading cell with its button.
  return (
    // The cell; aria-sort is "none" for the columns the table is not sorted by.
    <th className={`text-left ${edge ? 'px-6' : 'px-4'} py-2.5`} aria-sort={active ? (sort.ascending ? 'ascending' : 'descending') : 'none'}>
      {/* The button that sorts by this column. */}
      <button type="button" onClick={() => onSort(column)} className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 uppercase tracking-wide hover:text-slate-700">
        {/* The heading text, then the arrow, blue when this column is sorted. */}
        {label} <ArrowUpDown size={12} className={active ? 'text-blue-600' : 'text-slate-400'} />
      {/* End of the button. */}
      </button>
    {/* End of the heading cell. */}
    </th>
  );
}
