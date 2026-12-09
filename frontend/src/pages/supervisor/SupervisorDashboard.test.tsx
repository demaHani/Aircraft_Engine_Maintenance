// Frontend test: the Fleet Overview with a mocked api, checking the first-deployment state, the admin view, live refresh,
// the clickable risk distribution and the engine search.
// Run with npm test from the frontend folder; render draws the page in a fake browser and screen finds what a user sees.

// The test framework: describe groups tests, it is one test, expect checks a result, beforeEach runs before each test, vi replaces modules and functions with fakes.
import { beforeEach, describe, expect, it, vi } from 'vitest';
// The rendering helpers: fireEvent simulates clicks, typing and key presses, waitFor waits for a condition.
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
// State and the props type, for the helper that keeps the tab and the filters as App does.
import { useState } from 'react';
// The type of a component's props.
import type { ComponentProps } from 'react';
// The dashboard under test.
import SupervisorDashboard from './SupervisorDashboard';
// The type of the dashboard's tabs.
import type { OverviewTab } from './SupervisorDashboard';
// The real API module, which the tests replace with fakes below.
import { api } from '../../api/endpoints';
// The starting filters: none.
import { NO_FILTERS } from '../../lib/engines';
// Sample batch, engine and fleet summary builders.
import { batch, engine, fleetEngine, fleetSummary } from '../../test/fixtures';

// Replace the real API module with fakes: each endpoint the dashboard can call becomes a vi.fn().
vi.mock('../../api/endpoints', () => ({
  // The fake dashboard functions the page can call.
  api: { fleetSummary: vi.fn(), attention: vi.fn(), fleetJob: vi.fn(), startFleetAnalysis: vi.fn(), engines: vi.fn(), downloadTemplate: vi.fn() },
}));
// The typed view of the fake API, so each fake can be given its expected answer.
const mocked = vi.mocked(api);

// The props a test gives; the helper adds the tab and the filters.
type DashboardProps = Omit<ComponentProps<typeof SupervisorDashboard>, 'tab' | 'onTabChange' | 'filters' | 'onFiltersChange'>;

// Draws the dashboard as App does: App keeps the open tab and the engine-list filters, so this helper keeps them too.
function Dashboard(props: DashboardProps) {
  // The open tab, starting on the overview.
  const [tab, setTab] = useState<OverviewTab>('overview');
  // The engine-list filters, starting empty.
  const [filters, setFilters] = useState(NO_FILTERS);
  // The dashboard with the kept state and the test's props.
  return <SupervisorDashboard {...props} tab={tab} onTabChange={setTab} filters={filters} onFiltersChange={setFilters} />;
}

// A fleet of two assessed engines: one Critical and one Low.
const twoEngines = [fleetEngine('FD001_1', 'Critical', { healthScore: 3, rul: 4 }), fleetEngine('FD001_2', 'Low', { healthScore: 95, rul: 120 })];
// The summary of that fleet.
const twoEngineSummary = fleetSummary({ total: 2, counts: { Low: 1, Medium: 0, High: 0, Critical: 1 }, assessments: 2 });

// The engine ids at the start of each search suggestion, top to bottom.
const suggestedIds = () => screen.getAllByRole('option').map(option => option.textContent?.match(/^FD\d+_\d+/)?.[0]);

// Before each test: clear every fake, then give an empty attention list and an empty fleet.
beforeEach(() => {
  // Clear all fakes so one test cannot leak answers into the next.
  vi.resetAllMocks();
  // No engines need attention by default.
  mocked.attention.mockResolvedValue([]);
  // The engine list (for the search and the All Engines tab) is empty by default.
  mocked.engines.mockResolvedValue([]);
});

// The group of tests for the Fleet Overview.
describe('SupervisorDashboard', () => {
  // A new installation shows the empty state with zero counts and the import action.
  it('shows a genuine first-deployment state with counts from the database', async () => {
    // An empty fleet summary.
    mocked.fleetSummary.mockResolvedValue(fleetSummary());
    // The fake handler for the import button.
    const openBatches = vi.fn();
    // Draw the dashboard as a supervisor.
    render(<Dashboard role="supervisor" onSelectEngine={vi.fn()} onOpenBatches={openBatches} onJobFinished={vi.fn()} />);
    // The empty-state heading appears.
    expect(await screen.findByText('Your fleet data is not available yet')).toBeTruthy();
    // Each count label shows zero in the figure before it.
    for (const label of ['Registered engines', 'Imported batches', 'Completed assessments']) {
      // Read the number shown beside the label.
      expect(screen.getByText(label).previousElementSibling?.textContent).toBe('0');
    }
    // Click the import button.
    fireEvent.click(screen.getByRole('button', { name: /Import Engine Data/ }));
    // It opens the batches page.
    expect(openBatches).toHaveBeenCalledOnce();
    // The template button is also offered.
    expect(screen.getByRole('button', { name: /Download CSV Template/ })).toBeTruthy();
  });

  // An administrator sees the same empty state, but without an upload action.
  it('gives administrators the empty state without an upload action', async () => {
    // An empty fleet summary.
    mocked.fleetSummary.mockResolvedValue(fleetSummary());
    // Draw the dashboard as an administrator.
    render(<Dashboard role="admin" onSelectEngine={vi.fn()} onOpenBatches={vi.fn()} onJobFinished={vi.fn()} />);
    // The empty-state heading appears.
    expect(await screen.findByText('Your fleet data is not available yet')).toBeTruthy();
    // No import button is shown.
    expect(screen.queryByRole('button', { name: /Import Engine Data/ })).toBeNull();
    // The administrator can view the batches instead.
    expect(screen.getByRole('button', { name: /View data batches/ })).toBeTruthy();
  });

  // When the latest batch finishes, the figures, the attention list and the engine list are reloaded, and the callback fires once.
  it('refreshes every figure when the latest batch finishes', async () => {
    // Risk counts for three engines.
    const counts = { Low: 1, Medium: 0, High: 2, Critical: 0 };
    // A batch that is still analysing.
    const running = batch({ status: 'analyzing', completedAt: null, enginesToAnalyze: 3, analyzedEngines: 1 });
    // The first summary shows the running batch; later summaries show it completed.
    mocked.fleetSummary
      // The first fleet summary: a batch still analysing.
      .mockResolvedValueOnce(fleetSummary({ total: 3, counts, assessments: 3, batches: { total: 1, imported: 1, latest: running } }))
      // Later fleet summaries: the same counts with the batch completed.
      .mockResolvedValue(fleetSummary({ total: 3, counts, assessments: 3, batches: { total: 1, imported: 1, latest: batch() } }));
    // The attention list is empty at first, then holds one engine.
    mocked.attention.mockResolvedValueOnce([]).mockResolvedValue([engine()]);
    // The fake callback for when the batch finishes.
    const onJobFinished = vi.fn();
    // Draw the dashboard.
    render(<Dashboard role="supervisor" onSelectEngine={vi.fn()} onOpenBatches={vi.fn()} onJobFinished={onJobFinished} />);
    // The running progress appears.
    expect(await screen.findByText('1 of 3 engines analysed')).toBeTruthy();
    // The finish callback fires exactly once.
    await waitFor(() => expect(onJobFinished).toHaveBeenCalledOnce(), { timeout: 4000 });
    // The newly listed engine appears after the refresh.
    expect(await screen.findByText('FD001_1')).toBeTruthy();
    // The engine list was read again too: once on opening, once when the batch finished.
    expect(mocked.engines).toHaveBeenCalledTimes(2);
  });

  // A colour of the distribution bar lists the engines of its risk level; so does its legend entry.
  it('lists the engines of a risk level when its colour or legend entry is clicked', async () => {
    // The two-engine fleet.
    mocked.fleetSummary.mockResolvedValue(twoEngineSummary);
    // Its engines.
    mocked.engines.mockResolvedValue(twoEngines);
    // Draw the dashboard.
    render(<Dashboard role="supervisor" onSelectEngine={vi.fn()} onOpenBatches={vi.fn()} onJobFinished={vi.fn()} />);
    // A level without engines cannot be chosen from the legend.
    expect((await screen.findByRole('button', { name: 'Medium' })).hasAttribute('disabled')).toBe(true);
    // Click the red segment of the bar.
    fireEvent.click(screen.getByRole('button', { name: 'List the 1 engine at Critical risk' }));
    // The All Engines tab lists the Critical engine only.
    expect(await screen.findByText('FD001_1')).toBeTruthy();
    // The Low engine is not listed.
    expect(screen.queryByText('FD001_2')).toBeNull();
    // The Critical filter is on, and the count says how many of the fleet are shown.
    expect(screen.getByRole('button', { name: 'Critical (1)', pressed: true })).toBeTruthy();
    // The count of the shown engines.
    expect(screen.getByText('1 of 2 engines')).toBeTruthy();
    // Back on the overview, the green legend entry lists the Low engine.
    fireEvent.click(screen.getByRole('button', { name: 'Fleet Overview' }));
    // Click the legend entry.
    fireEvent.click(await screen.findByRole('button', { name: 'Low' }));
    // Only the Low engine is listed now.
    expect(await screen.findByText('FD001_2')).toBeTruthy();
    // The Critical engine is not.
    expect(screen.queryByText('FD001_1')).toBeNull();
  });

  // A summary tile lists the engines of its level; the attention list says how many urgent engines exist, and its order.
  it('lists engines from the summary tiles and explains the attention list', async () => {
    // Eleven Critical engines: more than the attention list shows.
    const critical = Array.from({ length: 11 }, (_, i) => fleetEngine(`FD001_${i + 1}`, 'Critical', { healthScore: 10, rul: 5 + i }));
    // The summary of that fleet.
    mocked.fleetSummary.mockResolvedValue(fleetSummary({ total: 11, counts: { Low: 0, Medium: 0, High: 0, Critical: 11 }, assessments: 11 }));
    // The ten most urgent, as the backend's attention list returns them.
    mocked.attention.mockResolvedValue(critical.slice(0, 10));
    // The whole fleet.
    mocked.engines.mockResolvedValue(critical);
    // Draw the dashboard.
    render(<Dashboard role="supervisor" onSelectEngine={vi.fn()} onOpenBatches={vi.fn()} onJobFinished={vi.fn()} />);
    // The note says the list shows the 10 most urgent of the 11, and in which order.
    expect(await screen.findByText('The 10 most urgent of 11 engines at High or Critical risk · most severe first, then the fewest cycles left')).toBeTruthy();
    // The Low tile has nothing to list.
    expect((screen.getByRole('button', { name: 'Low: 0 engines, 0% of assessed engines' }) as HTMLButtonElement).disabled).toBe(true);
    // The Critical tile lists all eleven Critical engines.
    fireEvent.click(screen.getByRole('button', { name: 'Critical: 11 engines, 100% of assessed engines' }));
    // The All Engines tab shows them all.
    expect(await screen.findByText('11 of 11 engines')).toBeTruthy();
  });

  // The header search suggests engines while typing; the keyboard chooses one.
  it('suggests matching engines while typing, and the arrow keys and Enter open one', async () => {
    // A summary for four engines.
    mocked.fleetSummary.mockResolvedValue(fleetSummary({ total: 4, counts: { Low: 4, Medium: 0, High: 0, Critical: 0 }, assessments: 4 }));
    // Four engines; two of them contain "fd002_10".
    mocked.engines.mockResolvedValue(['FD002_103', 'FD002_10', 'FD001_103', 'FD002_2'].map(id => fleetEngine(id, 'Low')));
    // The fake that records which engine is opened.
    const onSelectEngine = vi.fn();
    // Draw the dashboard.
    render(<Dashboard role="supervisor" onSelectEngine={onSelectEngine} onOpenBatches={vi.fn()} onJobFinished={vi.fn()} />);
    // The search box in the header.
    const box = await screen.findByRole('combobox', { name: 'Search engines' });
    // Type with a space instead of the underscore.
    fireEvent.change(box, { target: { value: 'fd002 10' } });
    // The exact id comes first, then the id that starts with the text.
    await waitFor(() => expect(suggestedIds()).toEqual(['FD002_10', 'FD002_103']));
    // The best match is highlighted.
    expect(screen.getAllByRole('option')[0].getAttribute('aria-selected')).toBe('true');
    // Arrow down moves the highlight to the second line.
    fireEvent.keyDown(box, { key: 'ArrowDown' });
    // The box names the highlighted line for screen readers.
    expect(box.getAttribute('aria-activedescendant')).toBe(screen.getAllByRole('option')[1].id);
    // Enter opens the highlighted engine.
    fireEvent.keyDown(box, { key: 'Enter' });
    // FD002_103 was opened.
    expect(onSelectEngine).toHaveBeenCalledWith('FD002_103');
  });

  // Escape closes the list, then clears the box; text without a match says so.
  it('closes the suggestions with Escape, clears the box with a second Escape, and says when nothing matches', async () => {
    // The two-engine fleet.
    mocked.fleetSummary.mockResolvedValue(twoEngineSummary);
    // Its engines.
    mocked.engines.mockResolvedValue(twoEngines);
    // Draw the dashboard.
    render(<Dashboard role="supervisor" onSelectEngine={vi.fn()} onOpenBatches={vi.fn()} onJobFinished={vi.fn()} />);
    // The search box.
    const box = await screen.findByRole('combobox', { name: 'Search engines' });
    // A text no engine id contains.
    fireEvent.change(box, { target: { value: 'FD009' } });
    // The list says so.
    expect(await screen.findByText('No engine ID contains “FD009”.')).toBeTruthy();
    // The first Escape closes the list.
    fireEvent.keyDown(box, { key: 'Escape' });
    // The message is gone and the box still holds the text.
    expect(screen.queryByText('No engine ID contains “FD009”.')).toBeNull();
    // The text is kept.
    expect((box as HTMLInputElement).value).toBe('FD009');
    // The second Escape clears the box.
    fireEvent.keyDown(box, { key: 'Escape' });
    // The box is empty.
    expect((box as HTMLInputElement).value).toBe('');
  });

  // The last line of the suggestions lists every match on the All Engines tab.
  it('lists every match on the All Engines tab from the last line of the suggestions', async () => {
    // Ten FD003 engines and one FD001 engine.
    const fleet = [...Array.from({ length: 10 }, (_, i) => fleetEngine(`FD003_${i + 1}`, 'Low')), fleetEngine('FD001_1', 'Critical')];
    // The summary of that fleet.
    mocked.fleetSummary.mockResolvedValue(fleetSummary({ total: 11, counts: { Low: 10, Medium: 0, High: 0, Critical: 1 }, assessments: 11 }));
    // Its engines.
    mocked.engines.mockResolvedValue(fleet);
    // Draw the dashboard.
    render(<Dashboard role="supervisor" onSelectEngine={vi.fn()} onOpenBatches={vi.fn()} onJobFinished={vi.fn()} />);
    // Type the dataset name.
    fireEvent.change(await screen.findByRole('combobox', { name: 'Search engines' }), { target: { value: 'FD003' } });
    // Eight suggestions show, and the last line offers all ten.
    fireEvent.click(await screen.findByRole('option', { name: 'Show all 10 matching engines' }));
    // The All Engines tab opens with the text in its search box.
    expect((screen.getByRole('textbox', { name: 'Search engines' }) as HTMLInputElement).value).toBe('FD003');
    // It lists the ten FD003 engines out of eleven.
    expect(screen.getByText('10 of 11 engines')).toBeTruthy();
  });

  // The tab and filters come from App, so they are still in place when the page is opened again after an engine's page.
  it('opens on the tab and filters that App kept', async () => {
    // The two-engine fleet.
    mocked.fleetSummary.mockResolvedValue(twoEngineSummary);
    // Its engines.
    mocked.engines.mockResolvedValue(twoEngines);
    // Draw the dashboard as App does after an engine's page: on All Engines with the Low filter.
    render(<SupervisorDashboard role="supervisor" tab="engines" onTabChange={vi.fn()} filters={{ search: '', risk: 'Low' }} onFiltersChange={vi.fn()}
                                // The other callbacks.
                                onSelectEngine={vi.fn()} onOpenBatches={vi.fn()} onJobFinished={vi.fn()} />);
    // The Low engine is listed.
    expect(await screen.findByText('FD001_2')).toBeTruthy();
    // The Critical engine is not.
    expect(screen.queryByText('FD001_1')).toBeNull();
  });
});
