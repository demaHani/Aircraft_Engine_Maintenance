// Shared loading and error displays, so every page looks the same while waiting or after a failure.
// LoadingBlock: a spinner with a label. ErrorBlock: a full-width red box with the message and an optional retry button.
// InlineError: a small red message inside a form or card.

// AlertCircle is the warning icon; Loader2 is the spinning icon, both from the lucide icon library.
import { AlertCircle, Loader2 } from 'lucide-react';

// The spinner shown while data is loading. `label` defaults to "Loading…".
export function LoadingBlock({ label = 'Loading…' }: { label?: string }) {
  // The loading box: a row with the spinner and its label, centred on the page.
  return (
    // role="status" lets screen readers announce the loading message.
    <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500" role="status">
      {/* The spinning icon, 16 pixels, animated by the spin class, followed by the label. */}
      <Loader2 size={16} className="animate-spin" /> {label}
    {/* End of the loading box. */}
    </div>
  );
}

// The full-width error box. `onRetry` is optional; when given, a "Try again" button is shown.
export function ErrorBlock({ message, onRetry }: { message: string; onRetry?: () => void }) {
  // The error box: a red panel with an icon, the message and an optional retry button.
  return (
    // role="alert" makes screen readers announce the error at once.
    <div className="m-6 flex items-start gap-2.5 p-4 rounded text-sm text-red-700" style={{ backgroundColor: '#fef2f2', border: '1px solid #fecaca' }} role="alert">
      {/* The warning icon, kept at the top of the box. */}
      <AlertCircle size={16} className="flex-shrink-0 mt-0.5" />
      {/* The message text, with the retry button underneath when one was given. */}
      <div className="flex-1">
        {/* The message the backend sent, shown as text. */}
        <p>{message}</p>
        {/* Show the retry button only when a retry action was given. */}
        {onRetry && (
          // The retry button calls the given function when clicked.
          <button onClick={onRetry} className="mt-2 text-xs font-medium text-red-700 underline hover:text-red-800">Try again</button>
        )}
      {/* End of the error message area. */}
      </div>
    {/* End of the error box. */}
    </div>
  );
}

// A small red message for use inside a form or a card.
export function InlineError({ message }: { message: string }) {
  // The compact error box: a smaller icon and the message text.
  return (
    // A compact red box with a smaller icon and text.
    <div className="flex items-start gap-2 p-3 rounded text-xs text-red-700" style={{ backgroundColor: '#fef2f2', border: '1px solid #fecaca' }} role="alert">
      {/* The warning icon at the start of the message. */}
      <AlertCircle size={13} className="flex-shrink-0 mt-0.5" />
      {/* The message text. */}
      <span>{message}</span>
    {/* End of the box. */}
    </div>
  );
}
