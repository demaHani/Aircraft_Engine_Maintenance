// Keeps a failure inside one page. When a page throws an error while React draws it, this box shows the error in the
// page area, and the sidebar and the top bar keep working. Without it, React removes the whole application from the
// screen and leaves a blank window.
// App gives it a key for each page, so opening another page starts it fresh. "Try again" draws the same page again,
// which loads its data again (for example after the server has been restarted).
// React only catches drawing errors in a class component, which is why this one component is a class.

// The base class for components written as classes.
import { Component } from 'react';
// The type of the content placed inside the box.
import type { ReactNode } from 'react';
// The warning icon.
import { AlertCircle } from 'lucide-react';

// The input: the page to draw.
interface Props {
  children: ReactNode; // the page
}

// What the box remembers: the error that stopped the page, or null while the page draws normally.
interface State {
  error: Error | null; // the error, or null
}

// The box around the page area.
export default class PageErrorBoundary extends Component<Props, State> {
  // The page draws normally at the start.
  state: State = { error: null };

  // React calls this when a page inside throws while drawing; the returned state shows the error instead of the page.
  static getDerivedStateFromError(error: Error): State {
    // Remember the error.
    return { error };
  }

  // Draws the page, or the error panel when the page failed.
  render() {
    // No error: the page itself.
    if (!this.state.error) return this.props.children;
    // The error panel, announced to screen readers at once.
    return (
      // The red panel with the icon, the explanation, the technical message and the button.
      <div className="m-6 flex items-start gap-2.5 p-4 rounded text-sm text-red-700" style={{ backgroundColor: '#fef2f2', border: '1px solid #fecaca' }} role="alert">
        {/* The warning icon, kept at the top. */}
        <AlertCircle size={16} className="flex-shrink-0 mt-0.5" />
        {/* The text and the button. */}
        <div className="flex-1 space-y-1">
          {/* What happened, in plain words. */}
          <p className="font-medium">This page could not be displayed.</p>
          {/* The technical message, for whoever investigates. */}
          <p className="font-mono text-xs">{this.state.error.message}</p>
          {/* What the person can do. */}
          <p className="text-xs">Try again, or open another page from the menu. If it keeps happening, tell your administrator and include the message above.</p>
          {/* The button that draws the page again. */}
          <button type="button" onClick={() => this.setState({ error: null })} className="mt-1 text-xs font-medium text-red-700 underline hover:text-red-800">
            {/* The button label. */}
            Try again
          {/* End of the button. */}
          </button>
        {/* End of the text. */}
        </div>
      {/* End of the panel. */}
      </div>
    );
  }
}
