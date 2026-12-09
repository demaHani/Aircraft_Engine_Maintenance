// The engine search of the Fleet Overview. As a person types, a list under the box shows the best-matching engines with
// their risk level, Health Score and remaining life:
//   * the best match is highlighted first; the arrow keys move the highlight, Enter opens the highlighted engine, and a
//     click opens any engine;
//   * Escape closes the list, and a second Escape clears the box;
//   * when more engines match than the list shows, its last line lists all of them on the All Engines tab.
// It follows the WAI-ARIA combobox pattern, so screen readers announce the list, the highlighted line and the number of
// matches.

// The React tools: unique ids, memoised values and state.
import { useId, useMemo, useState } from 'react';
// The types of a key press and of a mouse press.
import type { KeyboardEvent, MouseEvent } from 'react';
// The search and clear icons.
import { Search, X } from 'lucide-react';
// The engine type.
import type { Engine } from '../types';
// The search rule shared with the engine tables.
import { normalizeSearch, searchEngines } from '../lib/engines';
// The counted noun and the dataset label.
import { countLabel, datasetLabel } from '../lib/format';
// The risk badge.
import RiskBadge from './RiskBadge';
// The engine id with the searched part highlighted.
import SearchHighlight from './SearchHighlight';

// The inputs: the fleet, why it could not be loaded, and what to do with a chosen engine or with "Show all".
interface Props {
  engines: Engine[] | undefined; // the whole fleet, or undefined while it is still loading
  error: string | null; // why the fleet could not be loaded, or null
  onSelectEngine: (id: string) => void; // opens an engine's details
  onShowAll: (search: string) => void; // lists every matching engine on the All Engines tab
}

// The most engines the list shows; its last line offers the rest.
const MAX_SUGGESTIONS = 8;

// The search box with its list of matching engines.
export default function EngineSearch({ engines, error, onSelectEngine, onShowAll }: Props) {
  // The text in the box.
  const [text, setText] = useState('');
  // True while the list may show: the box has focus and Escape has not closed it.
  const [open, setOpen] = useState(false);
  // The position of the highlighted line.
  const [active, setActive] = useState(0);
  // A unique id for the list, which the box points to.
  const listId = useId();
  // Every matching engine, best match first.
  const matches = useMemo(() => searchEngines(engines ?? [], text), [engines, text]);
  // The engines the list shows.
  const shown = matches.slice(0, MAX_SUGGESTIONS);
  // True when more engines match than the list shows, which adds the "Show all" line.
  const hasMore = matches.length > shown.length;
  // How many lines the arrow keys move through: the engines, plus "Show all" when present.
  const lineCount = shown.length + (hasMore ? 1 : 0);
  // The highlighted line, kept inside the list if the fleet reloads with fewer matches.
  const current = Math.min(active, Math.max(lineCount - 1, 0));
  // The list shows while the box is open and something is typed.
  const expanded = open && normalizeSearch(text) !== '';
  // The id of the line at a position; the box names the highlighted one for screen readers.
  const lineId = (index: number) => `${listId}-line-${index}`;

  // Carries out a line: opens its engine, or lists every match.
  const choose = (index: number) => {
    // Close the list first.
    setOpen(false);
    // An engine line opens that engine; the last line shows every match.
    if (index < shown.length) onSelectEngine(shown[index].id);
    // The "Show all" line.
    else onShowAll(text);
  };

  // The keys the box reacts to.
  const handleKey = (event: KeyboardEvent<HTMLInputElement>) => {
    // The arrow keys open a closed list, or move the highlight, wrapping around at both ends.
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      // Keep the text cursor where it is.
      event.preventDefault();
      // A closed list opens first.
      if (!expanded) setOpen(true);
      // Down moves one line on; up moves one line back (adding lineCount - 1 wraps from the top to the bottom).
      else if (lineCount > 0) setActive((current + (event.key === 'ArrowDown' ? 1 : lineCount - 1)) % lineCount);
    // Enter carries out the highlighted line.
    } else if (event.key === 'Enter' && expanded && lineCount > 0) {
      // Nothing else should react to this Enter.
      event.preventDefault();
      // Open the engine, or list every match.
      choose(current);
    // Escape closes the list, or clears the box when the list is already closed.
    } else if (event.key === 'Escape') {
      // Close an open list; otherwise empty the box.
      if (expanded) setOpen(false); else setText('');
    }
  };

  // Keeps the focus in the box when a line or the clear button is pressed, so the list is not closed before the click.
  const keepFocus = (event: MouseEvent) => event.preventDefault();

  // The box and its list; the list is placed under the box, over the page.
  return (
    // The positioning box for the list.
    <div className="relative w-72">
      {/* The search icon inside the box. */}
      <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
      {/* The text box, announced as a combobox that controls the list. */}
      <input
        // A plain text box.
        type="text"
        // Screen readers announce a box with a list of suggestions.
        role="combobox"
        // The name screen readers announce.
        aria-label="Search engines"
        // The suggestions are a list.
        aria-autocomplete="list"
        // Whether the list is showing.
        aria-expanded={expanded}
        // The list this box controls, while it shows.
        aria-controls={expanded ? listId : undefined}
        // The highlighted line, while the list shows any.
        aria-activedescendant={expanded && lineCount > 0 ? lineId(current) : undefined}
        // The text typed so far.
        value={text}
        // Each change updates the text, highlights the best match and opens the list.
        onChange={event => { setText(event.target.value); setActive(0); setOpen(true); }}
        // Focusing the box shows the list again.
        onFocus={() => setOpen(true)}
        // Leaving the box closes the list.
        onBlur={() => setOpen(false)}
        // The keyboard controls.
        onKeyDown={handleKey}
        // The hint shown inside the empty box.
        placeholder="Search engines, e.g. FD002_103"
        // No suggestions from the browser's own form memory.
        autoComplete="off"
        // The box's style, including the focus ring.
        className="w-full border border-slate-200 rounded pl-8 pr-7 py-1.5 text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
      // End of the box's attributes.
      />
      {/* The clear button, shown when something is typed. */}
      {text && (
        // The button that empties the box; the focus stays in the box.
        <button type="button" aria-label="Clear the search" onMouseDown={keepFocus} onClick={() => setText('')}
                // The button's position inside the box, and its colours.
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600">
          {/* The clear icon. */}
          <X size={12} />
        {/* End of the clear button. */}
        </button>
      )}
      {/* A hidden line that screen readers read out whenever the number of matches changes. */}
      <p className="sr-only" aria-live="polite">{expanded && engines ? countLabel(matches.length, 'matching engine') : ''}</p>
      {/* The list under the box, while it shows. */}
      {expanded && (
        // The panel, wider than the box and aligned to its right edge.
        <div className="absolute right-0 z-20 mt-1 w-[26rem] max-w-[90vw] rounded-lg border border-slate-200 bg-white shadow-lg overflow-hidden">
          {/* While the fleet loads or after it failed: a message; with no match: a message; otherwise the list. */}
          {engines === undefined ? (
            // The fleet has not arrived: say why.
            <p className="px-3 py-3 text-xs text-slate-500">{error ? `The engine list could not be loaded: ${error}` : 'Loading engines…'}</p>
          // No engine id contains the text.
          ) : matches.length === 0 ? (
            // The message names the rule, so the person knows what to type.
            <p className="px-3 py-3 text-xs text-slate-500">No engine ID contains “{text.trim()}”.</p>
          // Otherwise the list of matching engines.
          ) : (
            // The list, named for screen readers.
            <ul id={listId} role="listbox" aria-label="Matching engines" className="py-1">
              {/* One line per suggested engine. */}
              {shown.map((engine, index) => (
                // The line: highlighted when active; hovering highlights it and a click opens the engine.
                <li
                  // The key for this line.
                  key={engine.id}
                  // The line's id, named by the box while highlighted.
                  id={lineId(index)}
                  // One choice of the list.
                  role="option"
                  // True for the highlighted line.
                  aria-selected={index === current}
                  // Keep the focus in the box during the click.
                  onMouseDown={keepFocus}
                  // Hovering highlights the line.
                  onMouseEnter={() => setActive(index)}
                  // A click opens the engine.
                  onClick={() => choose(index)}
                  // The line's layout; the highlighted line has a light blue background.
                  className={`flex items-center gap-3 px-3 py-2 cursor-pointer ${index === current ? 'bg-blue-50' : ''}`}
                // End of the line's attributes.
                >
                  {/* The left part: the engine id and its dataset. */}
                  <div className="min-w-0 flex-1">
                    {/* The engine id, with the typed part highlighted. */}
                    <p className="font-mono text-sm font-semibold text-slate-800"><SearchHighlight text={engine.id} search={text} /></p>
                    {/* The dataset and its number of flight conditions. */}
                    <p className="text-[11px] text-slate-500 truncate">{datasetLabel(engine.dataset, engine.operatingConditions)}</p>
                  {/* End of the left part. */}
                  </div>
                  {/* The right part: the risk badge, then the Health Score and remaining life when assessed. */}
                  <div className="flex-shrink-0 text-right">
                    {/* The engine's risk badge ("Not assessed" before its first assessment). */}
                    <RiskBadge risk={engine.analysis?.risk} size="sm" />
                    {/* The Health Score out of 100 and the remaining life in flight cycles. */}
                    {engine.analysis && (
                      // The two figures on one line.
                      <p className="mt-0.5 text-[11px] font-mono text-slate-500">
                        {/* The figures, rounded to whole numbers. */}
                        Health {Math.round(engine.analysis.healthScore)}/100 · RUL {countLabel(Math.round(engine.analysis.rul), 'cycle')}
                      {/* End of the figures. */}
                      </p>
                    )}
                  {/* End of the right part. */}
                  </div>
                {/* End of the line. */}
                </li>
              ))}
              {/* The last line, when more engines match than the list shows: every match on the All Engines tab. */}
              {hasMore && (
                // The "Show all" line, one more choice of the list.
                <li
                  // The line's id, named by the box while highlighted.
                  id={lineId(shown.length)}
                  // One choice of the list.
                  role="option"
                  // True when highlighted.
                  aria-selected={current === shown.length}
                  // Keep the focus in the box during the click.
                  onMouseDown={keepFocus}
                  // Hovering highlights the line.
                  onMouseEnter={() => setActive(shown.length)}
                  // A click lists every match.
                  onClick={() => choose(shown.length)}
                  // The line's style, set apart by a border.
                  className={`px-3 py-2 border-t border-slate-100 text-xs font-medium text-blue-700 cursor-pointer ${current === shown.length ? 'bg-blue-50' : ''}`}
                // End of the line's attributes.
                >
                  {/* The line's text with the number of matches. */}
                  Show all {matches.length} matching engines
                {/* End of the line. */}
                </li>
              )}
            {/* End of the list. */}
            </ul>
          )}
        {/* End of the panel. */}
        </div>
      )}
    {/* End of the search box. */}
    </div>
  );
}
