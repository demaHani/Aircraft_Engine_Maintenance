// useAsync: the standard way a page loads data from the backend. Usage: const { data, error, loading, reload } = useAsync(() => api.engines(), []);
// While the request runs, loading is true (pages show a spinner from AsyncState.tsx). Then data holds the answer, or error holds the message.

// The React tools: useCallback (a stable function), useEffect (run code after drawing), useRef (a box that survives redraws) and useState (a value that redraws the page).
import { useCallback, useEffect, useRef, useState } from 'react';

// Everything a page needs from a load: the data, the error, the loading flag, a reload function and a way to replace the data.
export interface AsyncState<T> {
  data: T | undefined; // the answer, or undefined before it arrives
  error: string | null; // the readable error message, or null
  loading: boolean; // true while a request is running
  reload: () => void; // load again
  setData: (value: T | ((previous: T | undefined) => T)) => void; // replace the data on screen without a request
}

/** Runs `load` on mount and whenever `deps` change; ignores results that arrive after a newer request started. */
export function useAsync<T>(load: () => Promise<T>, deps: unknown[] = []): AsyncState<T> {
  // The data returned by the last successful load.
  const [data, setData] = useState<T | undefined>(undefined);
  // The message of the last failed load, or null.
  const [error, setError] = useState<string | null>(null);
  // True while a load is running; starts true because the page loads as soon as it opens.
  const [loading, setLoading] = useState(true);
  // A counter that gives each request a number, so an old, slow answer can be ignored.
  const latest = useRef(0);
  // The newest load function, kept in a box so the effect does not restart when the function object changes.
  const loader = useRef(load);
  // Store the current load function on every redraw.
  loader.current = load;

  // The function that starts a load; it is created once and reused.
  const run = useCallback(() => {
    // Give this request the next number, and remember it as the latest.
    const id = ++latest.current;
    // Show the loading state and clear the old error.
    setLoading(true);
    // Clear the old error before starting the new request.
    setError(null);
    // Start the request and handle its success and its failure.
    loader.current().then(
      // On success, keep the answer only if no newer request has started since.
      value => { if (id === latest.current) { setData(value); setLoading(false); } },
      // On failure, keep the error only if no newer request has started since.
      err => { if (id === latest.current) { setError(err instanceof Error ? err.message : 'Something went wrong.'); setLoading(false); } },
    );
  // Start the load again whenever a dependency changes (the list is given by the caller).
  }, []);

  // eslint-disable-next-line react-hooks/exhaustive-deps
  // Run the load on mount and whenever a dependency changes; the lint rule is silenced because deps are chosen by the caller.
  useEffect(run, deps);
  // When the page goes away, bump the counter so any answer still on its way is ignored.
  useEffect(() => () => { latest.current += 1; }, []);

  // Give the page everything it needs.
  return { data, error, loading, reload: run, setData };
}
