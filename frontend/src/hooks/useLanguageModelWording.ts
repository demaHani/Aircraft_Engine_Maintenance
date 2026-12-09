// useLanguageModelWording: asks the backend to have Groq reword the explanation of the analysis on screen.
// Only analyses whose explanation is still built-in wording ('template') are sent; the backend stores the result.

// The React tools: a state value, a reference box for values that persist between redraws, and the effect hook.
import { useEffect, useRef, useState } from 'react';
// The Analysis type, and the API functions.
import type { Analysis } from '../types';
// The API functions used to request the wording.
import { api } from '../api/endpoints';

/**
 * Every analysis is stored with AeroGuard's built-in wording. When a language model is configured, this asks the
 * server, once per displayed analysis, to have it rewrite that wording. The server stores the result, so later
 * viewers and the PDF report reuse it, and the numbers never change. If the language model cannot answer, the
 * built-in wording simply stays (the server logs why) and the next visit tries again.
 *
 * Returns true while the displayed analysis's wording is being rewritten.
 */
export function useLanguageModelWording(engineId: string, analysis: Analysis | null | undefined, enabled: boolean,
                                        // The callback that receives the rewritten analysis.
                                        onWritten: (analysis: Analysis) => void): boolean {
  // The id of the analysis whose wording is being written right now, or null.
  const [writingId, setWritingId] = useState<string | null>(null);
  // The ids already requested; kept in a box so it survives redraws (and is used twice under React StrictMode).
  const requested = useRef(new Set<string>()); // one request per analysis, also under React StrictMode
  // The id of the analysis that still needs rewording: only when a model is enabled and the wording is built-in.
  const pendingId = enabled && analysis?.explanationSource === 'template' ? analysis.id : null;

  // Whenever the pending analysis changes, ask the server for the wording once.
  useEffect(() => {
    // Nothing to write, or this analysis was already requested: stop here.
    if (!pendingId || requested.current.has(pendingId)) return;
    // Remember this request, so it is not repeated.
    requested.current.add(pendingId);
    // Show that this analysis is being written.
    setWritingId(pendingId);
    // Send the request; on success pass the new analysis on, on failure do nothing.
    api.explainAnalysis(engineId, pendingId)
      // On success pass the new analysis on; on failure ignore it (the built-in wording stays).
      .then(onWritten, () => undefined)
      // When the request ends either way, clear the writing mark for this analysis (only if it is still the same one).
      .finally(() => setWritingId(id => (id === pendingId ? null : id)));
  // Run again only when the engine, the pending analysis or the callback changes.
  }, [engineId, pendingId, onWritten]);

  // True only while the analysis on screen is being rewritten.
  return writingId !== null && writingId === pendingId;
}
