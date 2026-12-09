// Frontend test: the box that keeps a failing page's error inside the page area (components/PageErrorBoundary.tsx).
// Run with npm test from the frontend folder; render draws it in a fake browser and screen finds what a user sees.

// The test framework functions: grouping, one test, the checks, and the fake-function helper.
import { describe, expect, it, vi } from 'vitest';
// The rendering helpers: fireEvent simulates clicks.
import { fireEvent, render, screen } from '@testing-library/react';
// The box under test.
import PageErrorBoundary from './PageErrorBoundary';

// Whether the sample page fails; the test changes it, as a restarted server would.
let failing = true;

// A sample page that fails the way the Data Batches page failed with an outdated server: a list it expects is missing.
function SamplePage() {
  // Fail while the flag is set.
  if (failing) throw new TypeError("Cannot read properties of undefined (reading 'map')");
  // Otherwise draw the page.
  return <p>Data Batches</p>;
}

// The group of tests for the box.
describe('PageErrorBoundary', () => {
  // The error stays inside the page area, and Try again draws the page again.
  it('shows a failing page\'s error in its place, and draws the page again on Try again', () => {
    // React reports the caught error on the console; keep the test output clean.
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {});
    // The fake browser also reports the thrown error unless its error event is cancelled, as a real browser does.
    const cancel = (event: ErrorEvent) => event.preventDefault();
    // Cancel those reports while the test runs.
    window.addEventListener('error', cancel);
    // Draw a navigation button beside the box, as the sidebar sits beside the page area.
    render(<><button type="button">Fleet Overview</button><PageErrorBoundary><SamplePage /></PageErrorBoundary></>);
    // The panel explains what happened and shows the technical message.
    expect(screen.getByRole('alert').textContent).toContain("This page could not be displayed.Cannot read properties of undefined (reading 'map')");
    // The navigation beside it is still there.
    expect(screen.getByRole('button', { name: 'Fleet Overview' })).toBeTruthy();
    // The cause is fixed (for example the server restarted).
    failing = false;
    // Try again.
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    // The page is drawn.
    expect(screen.getByText('Data Batches')).toBeTruthy();
    // The panel is gone.
    expect(screen.queryByRole('alert')).toBeNull();
    // Restore the console and the error reports.
    quiet.mockRestore();
    // Stop cancelling error reports.
    window.removeEventListener('error', cancel);
  });
});
