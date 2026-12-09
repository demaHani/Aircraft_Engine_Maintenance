// Frontend test: the engineers' Fleet page, with the API replaced by fakes so no backend is needed.
// How the frontend tests work: describe groups tests, it is one test with a readable name, and expect checks the result.
// render draws the component into a fake browser, screen finds what a user sees, and vi.fn creates a fake function.
// Run with npm test from the frontend folder.

// The test framework functions: grouping, one test, the checks, and the fake-function helper.
import { describe, expect, it, vi } from 'vitest';
// The rendering helpers from the testing library.
import { render, screen } from '@testing-library/react';
// The component under test, the API it uses, and the sample engine builder.
import FleetPage from './FleetPage';
// The fake API module the page reads engines from.
import { api } from '../../api/endpoints';
// The sample engine builder.
import { engine } from '../../test/fixtures';
// The starting filters: none.
import { NO_FILTERS } from '../../lib/engines';

// Replace the real API module with fakes: only engines and downloadTemplate exist in this test.
vi.mock('../../api/endpoints', () => ({ api: { engines: vi.fn(), downloadTemplate: vi.fn() } }));
// The fake API, typed so each fake can be set up with the expected answer.
const mocked = vi.mocked(api);

// The group of tests for the Fleet page.
describe('FleetPage', () => {
  // A new installation shows the explanation instead of an empty table.
  it('tells an engineer what to expect before any data exists', async () => {
    // The fleet is empty.
    mocked.engines.mockResolvedValue([]);
    // Draw the page with a fake click handler.
    render(<FleetPage filters={NO_FILTERS} onFiltersChange={vi.fn()} onSelectEngine={vi.fn()} />);
    // The heading about missing fleet data appears.
    expect(await screen.findByText('Your fleet data is not available yet')).toBeTruthy();
    // The engineer is told to wait for a supervisor's upload.
    expect(screen.getByText(/as soon as a supervisor uploads the first sensor-data batch/)).toBeTruthy();
    // Engineers have no import button.
    expect(screen.queryByRole('button', { name: /Import Engine Data/ })).toBeNull();
  });

  // An engine whose newest data is not yet assessed gets the "New data" tag, and only that one.
  it('marks engines whose newest data has not been assessed', async () => {
    // Two engines: one with outdated data, one current.
    mocked.engines.mockResolvedValue([engine({ id: 'FD001_7', assessment: 'outdated' }), engine({ id: 'FD001_8' })]);
    // Draw the page.
    render(<FleetPage filters={NO_FILTERS} onFiltersChange={vi.fn()} onSelectEngine={vi.fn()} />);
    // Wait for the first engine to appear.
    expect(await screen.findByText('FD001_7')).toBeTruthy();
    // Exactly one "New data" tag is shown.
    expect(screen.getAllByText('New data')).toHaveLength(1);
  });
});
