// Unit tests for components/Modal.tsx, the overlay every dialog and the notification drawer use: it is a named dialog,
// takes the keyboard focus and keeps it inside, closes with Escape and (unless told otherwise) with a click on the
// backdrop, and gives the focus back to the button that opened it.
// Run with npm test from the frontend folder.

// The test framework functions: grouping, one test, and the checks.
import { describe, expect, it } from 'vitest';
// Draw a component, find what a person sees, and simulate clicks and key presses.
import { fireEvent, render, screen } from '@testing-library/react';
// The React state hook, for the sample page.
import { useState } from 'react';
// The component under test.
import Modal from './Modal';

// A sample page: a button that opens a dialog holding two buttons. `closeOnBackdrop` is passed on to the dialog.
function Page({ closeOnBackdrop }: { closeOnBackdrop?: boolean }) {
  // Whether the dialog is open.
  const [open, setOpen] = useState(false);
  // The opener button, and the dialog while it is open.
  return (
    // Two parts side by side.
    <>
      {/* The button that opens the dialog. */}
      <button onClick={() => setOpen(true)}>Open</button>
      {/* The dialog, with a backdrop the tests can find by its class. */}
      {open && (
        // The dialog under test.
        <Modal label="Sample dialog" onClose={() => setOpen(false)} layer="" backdrop="backdrop" panel="" closeOnBackdrop={closeOnBackdrop}>
          {/* Its first control. */}
          <button>First</button>
          {/* Its last control. */}
          <button>Last</button>
        {/* End of the dialog. */}
        </Modal>
      )}
    {/* End of the page. */}
    </>
  );
}

// Opens the sample dialog the way a keyboard user does: focus the opener, then press it. Returns the opener.
function open(): HTMLElement {
  // The opener button.
  const opener = screen.getByRole('button', { name: 'Open' });
  // Give it the focus, as Tab would.
  opener.focus();
  // Press it.
  fireEvent.click(opener);
  // Hand it back for the focus checks.
  return opener;
}

// The group of tests for the overlay.
describe('Modal', () => {
  // Screen readers get a named, modal dialog; the focus moves in, and Escape closes it and returns the focus.
  it('is a named dialog that takes the focus, and Escape closes it and gives the focus back', () => {
    // Draw the page.
    render(<Page />);
    // Open the dialog.
    const opener = open();
    // The dialog, found by its role and name.
    const dialog = screen.getByRole('dialog', { name: 'Sample dialog' });
    // It tells screen readers that the page behind it is out of reach.
    expect(dialog.getAttribute('aria-modal')).toBe('true');
    // The focus moved into it.
    expect(document.activeElement).toBe(dialog);
    // Press Escape.
    fireEvent.keyDown(document, { key: 'Escape' });
    // The dialog is closed...
    expect(screen.queryByRole('dialog')).toBeNull();
    // ...and the focus is back on the button that opened it.
    expect(document.activeElement).toBe(opener);
  });

  // Tab on the last control goes round to the first; Shift+Tab on the first goes round to the last.
  it('keeps Tab and Shift+Tab inside the dialog', () => {
    // Draw the page and open the dialog.
    render(<Page />);
    // Open it.
    open();
    // Its two controls.
    const [first, last] = [screen.getByRole('button', { name: 'First' }), screen.getByRole('button', { name: 'Last' })];
    // The focus on the last control.
    last.focus();
    // Tab goes round to the first control...
    fireEvent.keyDown(document, { key: 'Tab' });
    // ...which now has the focus.
    expect(document.activeElement).toBe(first);
    // Shift+Tab goes round to the last control.
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true });
    // The last control has the focus again.
    expect(document.activeElement).toBe(last);
  });

  // A click on the backdrop closes the dialog, unless closeOnBackdrop is false (a form whose typing would be lost).
  it('closes on a backdrop click unless told not to', () => {
    // A page whose dialog closes on a backdrop click.
    const closing = render(<Page />);
    // Open it.
    open();
    // Click the backdrop.
    fireEvent.click(closing.container.querySelector('.backdrop')!);
    // The dialog closed.
    expect(screen.queryByRole('dialog')).toBeNull();
    // Remove that page.
    closing.unmount();
    // A page whose dialog stays open.
    const staying = render(<Page closeOnBackdrop={false} />);
    // Open it.
    open();
    // Click the backdrop.
    fireEvent.click(staying.container.querySelector('.backdrop')!);
    // The dialog is still open.
    expect(screen.getByRole('dialog', { name: 'Sample dialog' })).toBeTruthy();
  });
});
