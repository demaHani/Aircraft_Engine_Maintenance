// Shows a text, such as an engine id, with the part that matches the search highlighted, so a person sees why an engine
// was found. It uses the same matching rule as the search itself (lib/engines.ts).

// The rule that finds the matching part.
import { findMatch } from '../lib/engines';

// The inputs: the text to show and the search typed.
interface Props {
  text: string; // the text shown, for example "FD002_103"
  search: string; // the search text, as typed
}

// The text, with the matching part inside a <mark> element (the HTML element for highlighted text).
export default function SearchHighlight({ text, search }: Props) {
  // The matching range, or null.
  const match = findMatch(text, search);
  // No match: the plain text.
  if (!match) return <>{text}</>;
  // The start and the end of the match.
  const [start, end] = match;
  // The text before the match, the highlighted match, and the text after it.
  return (
    // A fragment groups the three parts without adding an element around them.
    <>
      {/* The text before the match. */}
      {text.slice(0, start)}
      {/* The match, on a light amber background. */}
      <mark className="bg-amber-100 text-inherit rounded-sm">{text.slice(start, end)}</mark>
      {/* The text after the match. */}
      {text.slice(end)}
    {/* End of the fragment. */}
    </>
  );
}
