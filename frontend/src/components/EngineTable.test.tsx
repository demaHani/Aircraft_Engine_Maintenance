// Frontend test: the shared engine list (components/EngineTable.tsx) with a small sample fleet, checking the search, the
// risk filter, the highlighted match, clearing the filters and sorting by a column.
// Run with npm test from the frontend folder; render draws the list in a fake browser and screen finds what a user sees.

// The test framework functions: grouping, one test, the checks, and the fake-function helper.
import { describe, expect, it, vi } from 'vitest';
// The rendering helpers: fireEvent simulates clicks and typing.
import { fireEvent, render, screen } from '@testing-library/react';
// State, for the helper that keeps the filters as App does.
import { useState } from 'react';
// The list under test.
import EngineTable from './EngineTable';
// The starting filters: none.
import { NO_FILTERS } from '../lib/engines';
// The sample engine builder.
import { fleetEngine } from '../test/fixtures';
// The engine type.
import type { Engine } from '../types';

// The sample fleet: one engine per risk level used, and one never assessed.
const fleet = [
  // A Critical engine.
  fleetEngine('FD001_1', 'Critical', { healthScore: 3, rul: 4 }),
  // A Low-risk engine.
  fleetEngine('FD001_10', 'Low', { healthScore: 95, rul: 120 }),
  // A High-risk engine.
  fleetEngine('FD002_103', 'High', { healthScore: 40, rul: 30 }),
  // An engine that has not been assessed yet.
  fleetEngine('FD003_5'),
];

// Draws the list with filters kept in state, as App keeps them.
function List({ engines, onSelectEngine }: { engines: Engine[]; onSelectEngine: (id: string) => void }) {
  // The filters, starting empty.
  const [filters, setFilters] = useState(NO_FILTERS);
  // The list with the stored filters.
  return <EngineTable engines={engines} filters={filters} onFiltersChange={setFilters} onSelectEngine={onSelectEngine} />;
}

// The engine ids of the table rows, top to bottom (each row's text starts with its id).
const rowIds = () => screen.getAllByRole('row').slice(1).map(row => row.textContent?.match(/^FD\d+_\d+/)?.[0]);

// The group of tests for the engine list.
describe('EngineTable', () => {
  // The search and the risk filter work together, and one click clears both.
  it('filters by the typed text and the risk level, highlights the match, and clears both', () => {
    // Draw the list; the fake records which engine a row click opens.
    const onSelectEngine = vi.fn();
    // Draw it with the sample fleet.
    render(<List engines={fleet} onSelectEngine={onSelectEngine} />);
    // Type "10": FD001_10 and FD002_103 contain it.
    fireEvent.change(screen.getByRole('textbox', { name: 'Search engines' }), { target: { value: '10' } });
    // Only those two rows remain, most urgent first.
    expect(rowIds()).toEqual(['FD002_103', 'FD001_10']);
    // The count says how many of the fleet are shown.
    expect(screen.getByText('2 of 4 engines')).toBeTruthy();
    // The typed text is highlighted in both ids.
    expect([...document.querySelectorAll('mark')].map(mark => mark.textContent)).toEqual(['10', '10']);
    // The High filter keeps the search text and narrows the list to FD002_103.
    fireEvent.click(screen.getByRole('button', { name: 'High (1)' }));
    // Only that row remains.
    expect(rowIds()).toEqual(['FD002_103']);
    // The High filter shows as on.
    expect(screen.getByRole('button', { name: 'High (1)', pressed: true })).toBeTruthy();
    // A click on the row opens that engine.
    fireEvent.click(screen.getAllByRole('row')[1]);
    // The engine's id was passed on.
    expect(onSelectEngine).toHaveBeenCalledWith('FD002_103');
    // Keyboard users open it with the row's named button (Tab to it, then Enter, which clicks it).
    fireEvent.click(screen.getByRole('button', { name: 'Open engine FD002_103' }));
    // One more call, not two: the button's click reaches the row's handler only.
    expect(onSelectEngine.mock.calls).toEqual([['FD002_103'], ['FD002_103']]);
    // Clear filters removes the search text and the risk level.
    fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
    // Every engine is back, and the count is the fleet's.
    expect(rowIds()).toHaveLength(4);
    // The count of the whole fleet.
    expect(screen.getByText('4 engines')).toBeTruthy();
  });

  // Nothing matching shows a message with its own clear button.
  it('explains when nothing matches and offers to clear the filters', () => {
    // Draw the list.
    render(<List engines={fleet} onSelectEngine={vi.fn()} />);
    // Type a text no id contains.
    fireEvent.change(screen.getByRole('textbox', { name: 'Search engines' }), { target: { value: 'FD009' } });
    // The message replaces the table.
    expect(screen.getByText('No engines match your filters')).toBeTruthy();
    // Its button clears the filters.
    fireEvent.click(screen.getByRole('button', { name: 'Clear all filters' }));
    // The table is back with every engine.
    expect(rowIds()).toHaveLength(4);
  });

  // A column heading sorts; a second click reverses.
  it('sorts by a clicked column heading and reverses on a second click', () => {
    // Draw the list.
    render(<List engines={fleet} onSelectEngine={vi.fn()} />);
    // The Health heading's button.
    const health = screen.getByRole('button', { name: 'Health' });
    // Sort by Health Score.
    fireEvent.click(health);
    // The least healthy engine first; the engine not yet assessed last.
    expect(rowIds()).toEqual(['FD001_1', 'FD002_103', 'FD001_10', 'FD003_5']);
    // The heading tells screen readers the order.
    expect(health.closest('th')?.getAttribute('aria-sort')).toBe('ascending');
    // A second click reverses the order.
    fireEvent.click(health);
    // The healthiest engine first now; the engine not yet assessed stays last, like a blank cell in a spreadsheet.
    expect(rowIds()).toEqual(['FD001_10', 'FD002_103', 'FD001_1', 'FD003_5']);
    // The heading now says descending.
    expect(health.closest('th')?.getAttribute('aria-sort')).toBe('descending');
  });
});
