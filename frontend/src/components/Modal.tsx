// An overlay above the page. Every dialog (batch details, report preview, account edit, confirmation) and the
// notification drawer use it, so all of them behave the same way for keyboard and screen-reader users:
// - screen readers announce it as a dialog, with its name (`label`);
// - the keyboard focus moves into it when it opens and stays inside it (Tab and Shift+Tab go round its controls);
// - Escape closes it, and so does a click on the dark backdrop (unless `closeOnBackdrop` is false, as for a form whose
//   typed values would be lost);
// - when it closes, the focus returns to where it was before, usually the button that opened it.
// The caller chooses the look with three class lists: the full-screen layer, the backdrop, and the panel.

// The React tools: the effect hook and a reference to a page element.
import { useEffect, useRef } from 'react';
// The type of anything React can display.
import type { ReactNode } from 'react';

// The elements a person can reach with Tab inside the panel (disabled controls are skipped, as the browser does).
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

// The inputs of the overlay.
interface Props {
  label: string; // the dialog's name for screen readers, for example "Batch B-001"
  onClose: () => void; // closes the overlay (Escape, the backdrop, or a close button inside)
  layer: string; // the classes of the full-screen layer: where the panel sits on the screen
  backdrop: string; // the classes of the dark backdrop behind the panel
  panel: string; // the classes of the panel, the dialog itself
  closeOnBackdrop?: boolean; // false keeps the overlay open when the backdrop is clicked
  children: ReactNode; // the panel's content
}

/** An accessible overlay dialog: named, focus kept inside, Escape and the backdrop close it, focus given back. */
export default function Modal({ label, onClose, layer, backdrop, panel, closeOnBackdrop = true, children }: Props) {
  // The panel element, to move the focus into it and keep it there.
  const panelRef = useRef<HTMLDivElement>(null);
  // The latest close function: the key handler below is set up once and reads it from here.
  const closeRef = useRef(onClose);
  // Keep it current after every render.
  useEffect(() => { closeRef.current = onClose; });

  // On opening: remember the focused element, focus the panel, and handle Escape and Tab. On closing: undo it all.
  useEffect(() => {
    // The element that had the focus before the overlay opened, usually the button that opened it.
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    // Move the focus to the panel, so screen readers read the dialog and Tab starts inside it.
    panelRef.current?.focus();
    // The key handler for the whole page while the overlay is open.
    const onKey = (event: KeyboardEvent) => {
      // Escape closes the overlay.
      if (event.key === 'Escape') { closeRef.current(); return; }
      // The panel element, if it is on the page.
      const panelElement = panelRef.current;
      // Only Tab is handled further.
      if (event.key !== 'Tab' || !panelElement) return;
      // The controls inside the panel, in page order.
      const items = Array.from(panelElement.querySelectorAll<HTMLElement>(FOCUSABLE));
      // With nothing to focus, the focus stays on the panel.
      if (items.length === 0) { event.preventDefault(); return; }
      // The first and the last control.
      const [first, last] = [items[0], items[items.length - 1]];
      // The element that has the focus now.
      const current = document.activeElement;
      // Shift+Tab on the first control (or on the panel itself) goes round to the last one.
      if (event.shiftKey && (current === first || current === panelElement)) { event.preventDefault(); last.focus(); }
      // Tab on the last control (or from anywhere outside the panel) goes round to the first one.
      else if (!event.shiftKey && (current === last || !panelElement.contains(current))) { event.preventDefault(); first.focus(); }
    };
    // Listen to the keyboard while the overlay is open.
    document.addEventListener('keydown', onKey);
    // On closing: stop listening, and give the focus back to the opener if it is still on the page.
    return () => {
      // Stop listening.
      document.removeEventListener('keydown', onKey);
      // Return the focus.
      if (opener?.isConnected) opener.focus();
    };
  // Set up once, when the overlay opens.
  }, []);

  // The full-screen layer: the backdrop, then the panel above it.
  return (
    // The layer covers the whole window, above the page.
    <div className={`fixed inset-0 z-50 ${layer}`}>
      {/* The dark backdrop; a click on it closes the overlay unless closeOnBackdrop is false. Screen readers skip it. */}
      <div className={backdrop} onClick={closeOnBackdrop ? onClose : undefined} aria-hidden="true" />
      {/* The panel: the dialog itself, named for screen readers. tabIndex -1 lets it take the focus without being a
          Tab stop. */}
      <div ref={panelRef} role="dialog" aria-modal="true" aria-label={label} tabIndex={-1} className={`${panel} focus:outline-none`}>
        {/* The content the caller gives. */}
        {children}
      {/* End of the panel. */}
      </div>
    {/* End of the layer. */}
    </div>
  );
}
