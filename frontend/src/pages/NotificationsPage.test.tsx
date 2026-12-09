// Frontend test: the Notifications page shows the counts of the whole inbox and lists older notifications on request.
// Run with npm test from the frontend folder.

// The test framework functions: grouping, one test, the checks, and fakes.
import { describe, expect, it, vi } from 'vitest';
// Draw the page, find what a person sees, and simulate clicks.
import { fireEvent, render, screen } from '@testing-library/react';
// The page under test.
import NotificationsPage from './NotificationsPage';
// The sample notification builder.
import { notification } from '../test/fixtures';

// Draws the page with two listed notifications and the given counts; returns the fake "show older" action.
function renderPage(unread: number, total: number) {
  // The action the button calls.
  const onShowOlder = vi.fn();
  // The page, with one unread and one read notification listed.
  render(<NotificationsPage notifications={[notification({ id: 'd1' }), notification({ id: 'd2', read: true })]}
                            // The counts of the whole inbox and the action that lists older notifications.
                            unread={unread} total={total} onShowOlder={onShowOlder}
                            // No error, and actions that do nothing.
                            error={null} onMarkRead={vi.fn()} onMarkAllRead={vi.fn()} onAcknowledge={vi.fn()} />);
  // Hand back the fake action.
  return onShowOlder;
}

// The group of tests for the Notifications page.
describe('NotificationsPage', () => {
  // The heading counts the whole inbox, and the button under the list asks for older notifications.
  it('shows the counts of the whole inbox and lists older notifications on request', () => {
    // 1,204 notifications in all, 1,203 unread, 2 listed.
    const onShowOlder = renderPage(1203, 1204);
    // The heading gives the counts of the whole inbox, with thousands separators.
    expect(screen.getByText('1,203 unread · 1,204 total')).toBeTruthy();
    // The button says how many are not listed yet...
    fireEvent.click(screen.getByRole('button', { name: 'Show older notifications (1,202 more)' }));
    // ...and asks for them.
    expect(onShowOlder).toHaveBeenCalledOnce();
  });

  // When every notification is listed, there is no button.
  it('offers no older notifications when all are listed', () => {
    // Two notifications in all, both listed.
    renderPage(1, 2);
    // No button.
    expect(screen.queryByRole('button', { name: /Show older notifications/ })).toBeNull();
  });
});
