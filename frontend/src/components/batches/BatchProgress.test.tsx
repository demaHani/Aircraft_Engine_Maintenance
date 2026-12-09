// Frontend test: renders BatchProgress for sample batches and checks what the user sees.
// How the frontend tests work: describe groups tests, it is one test with a readable name, and expect checks the result.
// render draws the component into a fake browser, screen finds what a user sees, and vi.fn creates a fake function.
// Run with npm test from the frontend folder.

// The test framework functions, the click helper, and the rendering helpers.
import { describe, expect, it, vi } from 'vitest';
// Simulates clicks, and renders the component and finds elements on screen.
import { fireEvent, render, screen } from '@testing-library/react';
// The component under test and the sample batch builder.
import BatchProgress from './BatchProgress';
// The sample batch builder used by the tests.
import { batch } from '../../test/fixtures';

// The group of tests for the progress panel.
describe('BatchProgress', () => {
  // The measured numbers are shown while engines are analysed.
  it('shows measured progress while engines are analysed', () => {
    // Draw a batch with 50 engines to analyse, 15 done.
    render(<BatchProgress batch={batch({ status: 'analyzing', completedAt: null, enginesToAnalyze: 50, analyzedEngines: 15, failedEngines: 0 })} />);
    // The running step is named in the heading.
    expect(screen.getByText('Analysing engines…')).toBeTruthy();
    // The sentence under the bar gives the exact counts.
    expect(screen.getByText('15 of 50 engines analysed · 35 remaining')).toBeTruthy();
    // The progress bar reports 30 percent.
    expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('30');
    // The import step is done.
    expect(screen.getByLabelText('Importing observations: done')).toBeTruthy();
    // The analysis step is active.
    expect(screen.getByLabelText('Analysing engines: active')).toBeTruthy();
  });

  // No percentage is shown while the duration of a step is unknown.
  it('never invents a percentage for stages whose duration is unknown', () => {
    // A batch that is still validating.
    render(<BatchProgress batch={batch({ status: 'validating', importedAt: null, completedAt: null, totalRows: 0 })} />);
    // The running step is named.
    expect(screen.getByText('Validating data…')).toBeTruthy();
    // The progress bar has no value, so no percentage is claimed.
    expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBeNull();
  });

  // The retry button appears when analyses failed, and it calls the handler.
  it('offers a retry when analyses failed', () => {
    // A fake retry handler.
    const onRetry = vi.fn();
    // Draw a partly analysed batch with one failure and the retry handler.
    render(<BatchProgress batch={batch({ status: 'partially_analyzed', analyzedEngines: 2, failedEngines: 1 })} onRetry={onRetry} />);
    // Click the retry button for the one failed analysis.
    fireEvent.click(screen.getByRole('button', { name: /Retry 1 failed analysis/ }));
    // The handler was called exactly once.
    expect(onRetry).toHaveBeenCalledOnce();
  });
});
