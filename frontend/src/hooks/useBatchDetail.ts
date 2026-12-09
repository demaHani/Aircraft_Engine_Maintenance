// useBatchDetail: watches one batch while the backend processes it, giving the live progress on the Data Batches page.
// Numbers shown are the real counts the backend saved after every engine.

// The React tools used here: a state value, a reference box, a side-effect hook, and a stable callback.
import { useCallback, useEffect, useRef, useState } from 'react';
// The API functions and the helper that says whether a status is still processing.
import { api } from '../api/endpoints';
// The helper that says whether a batch status is still processing.
import { isBatchActive } from '../lib/batches';
// The types of a batch and of its detail answer.
import type { Batch, BatchDetail } from '../types';

// How long to wait between checks while the batch is processing, in milliseconds (1 second).
const POLL_MS = 1000;

/**
 * Loads one batch and, while the backend is still processing it, polls for its real progress.
 * `onFinished` runs once when a batch watched here moves from processing to a final status.
 */
export function useBatchDetail(batchId: string | null, onFinished?: (batch: Batch) => void) {
  // The last loaded batch with its engine results.
  const [detail, setDetail] = useState<BatchDetail | null>(null);
  // The message of the last failed load, or null.
  const [error, setError] = useState<string | null>(null);
  // A counter; changing it starts watching the batch again (used after a retry).
  const [generation, setGeneration] = useState(0);
  // The newest onFinished callback, kept in a box so the effect does not restart when it changes.
  const finished = useRef(onFinished);
  // Store the current callback on every redraw.
  finished.current = onFinished;

  // Starts watching the batch whenever the batch id or the generation changes.
  useEffect(() => {
    // Clear what was shown for the previous batch.
    setDetail(null);
    // Clear the old error before the next load.
    setError(null);
    // No batch selected: nothing to watch.
    if (!batchId) return;
    // Set to true when the effect is cleaned up, so late answers are ignored.
    let cancelled = false;
    // The handle of the pending timer, so it can be cancelled.
    let timer: number | undefined;
    // True once the batch has been seen in an active status.
    let wasActive = false;

    // Load the batch once, then decide whether to check again.
    const load = async () => {
      // A failed request is handled below, so the call sits in a try block.
      try {
        // Fetch the batch and its engine results.
        const next = await api.batch(batchId);
        // The page moved on or closed: stop here.
        if (cancelled) return;
        // Show the new numbers and clear any old error.
        setDetail(next);
        // Clear the old error before the next load.
        setError(null);
        // Still processing: remember that, and check again after one second.
        if (isBatchActive(next.batch.status)) {
          // Note that the batch has been active.
          wasActive = true;
          // Schedule the next check.
          timer = window.setTimeout(load, POLL_MS);
        // It just finished: tell the page once.
        } else if (wasActive) {
          // Call the finished callback with the final batch.
          finished.current?.(next.batch);
        }
      // A failed request: show the error and try again later.
      } catch (err) {
        // The page moved on or closed: stop here.
        if (cancelled) return;
        // Show the error readably.
        setError(err instanceof Error ? err.message : 'The batch could not be loaded.');
        // Try again after three seconds.
        timer = window.setTimeout(load, POLL_MS * 3);
      }
    };
    // Start the first load now; `void` ignores the returned promise.
    void load();
    // Cleanup: stop any late answer and cancel the pending timer.
    return () => { cancelled = true; window.clearTimeout(timer); };
  // Watch again whenever the batch id or the generation changes.
  }, [batchId, generation]);

  /** Start watching again, e.g. after a retry put the batch back into processing. */
  const reload = useCallback(() => setGeneration(g => g + 1), []);
  // Give the page the detail, the error, and the reload function.
  return { detail, error, reload };
}
