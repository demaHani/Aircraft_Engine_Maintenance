// useNotifications: the signed-in user's notification inbox, shared by the top-bar bell, the sidebar badge, the drawer and the Notifications page.
// App.tsx creates it once and passes it down. It loads on sign-in and every 30 seconds, and updates the screen before the server answers.
// The list holds the newest 100 notifications, and 100 more each time the person asks for older ones (showOlder). The
// unread and total counts come from the server and cover the whole inbox, not only the notifications listed.

// The React tools: a stable callback, the effect hook and a state value.
import { useCallback, useEffect, useState } from 'react';
// The API functions and the Notification type.
import { api } from '../api/endpoints';
// The Notification type of one inbox item.
import type { Notification } from '../types';

// How often the inbox is refreshed, in milliseconds (30 seconds; the underscores only make the number easier to read).
const POLL_MS = 30_000;
// How many notifications are listed at first, and how many more each "show older" adds.
const PAGE = 100;
// The counts before the first load, and after a sign-out.
const NO_COUNTS = { unread: 0, total: 0 };

/** Keeps the signed-in user's notifications fresh: loads on mount, polls, and refreshes after every change. */
export function useNotifications(enabled: boolean) {
  // The list of notifications on screen, newest first.
  const [items, setItems] = useState<Notification[]>([]);
  // How many of the user's notifications are unread, and how many there are in all (the server counts them).
  const [counts, setCounts] = useState(NO_COUNTS);
  // How many of the newest notifications are listed.
  const [limit, setLimit] = useState(PAGE);
  // The message of the last failed load, or null.
  const [error, setError] = useState<string | null>(null);

  // Reload the inbox from the server; a failure shows a readable message.
  const refresh = useCallback(async () => {
    // A failed request is handled below.
    try {
      // The newest `limit` notifications and the counts of the whole inbox.
      const inbox = await api.notifications(limit);
      // Replace the list with the server's answer.
      setItems(inbox.notifications);
      // Keep the counts.
      setCounts({ unread: inbox.unread, total: inbox.total });
      // Clear the old error after a successful load.
      setError(null);
    // A failed load: show why the inbox could not be loaded.
    } catch (err) {
      // Show why the inbox could not be loaded.
      setError(err instanceof Error ? err.message : 'Notifications could not be loaded.');
    }
  // Re-created when the number listed changes, so the next load lists that many.
  }, [limit]);

  // While signed in, load now and every 30 seconds (and at once when more are to be listed); when signed out, clear.
  useEffect(() => {
    // Not signed in: empty the list, reset the counts and the length, and stop.
    if (!enabled) { setItems([]); setCounts(NO_COUNTS); setLimit(PAGE); return; }
    // Load the inbox straight away.
    void refresh();
    // Load it again every 30 seconds.
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    // Cleanup: stop the timer when signed out or when the page goes away.
    return () => window.clearInterval(timer);
  // Run the load again whenever the signed-in state or the function changes.
  }, [enabled, refresh]);

  // Mark one notification as read: update the screen first, then tell the server.
  const markRead = useCallback(async (id: string) => {
    // Only an unread notification lowers the unread count.
    const wasUnread = items.some(n => n.id === id && !n.read);
    // Change this notification to read on screen straight away.
    setItems(prev => prev.map(n => (n.id === id ? { ...n, read: true } : n)));
    // One fewer unread.
    if (wasUnread) setCounts(c => ({ ...c, unread: Math.max(0, c.unread - 1) }));
    // If the server call fails, reload so the screen shows the real state.
    try { await api.markRead(id); } catch { await refresh(); }
  // Re-created when the list or the refresh function changes.
  }, [items, refresh]);

  // Mark every notification as read: update the screen first, then tell the server.
  const markAllRead = useCallback(async () => {
    // Change every notification to read on screen straight away.
    setItems(prev => prev.map(n => ({ ...n, read: true })));
    // Nothing is unread any more, listed or not.
    setCounts(c => ({ ...c, unread: 0 }));
    // If the server call fails, reload so the screen shows the real state.
    try { await api.markAllRead(); } catch { await refresh(); }
  // Mark all notifications read; the function changes only when the refresh function does.
  }, [refresh]);

  // Acknowledge an alert: wait for the server, then reload, because the alert's status must come from the server.
  const acknowledge = useCallback(async (alertId: string) => {
    // Send the acknowledgement.
    await api.acknowledge(alertId);
    // Reload the inbox to show the new status.
    await refresh();
  // Acknowledge an alert; the function changes only when the refresh function does.
  }, [refresh]);

  // List 100 more of the older notifications (the effect above loads them at once).
  const showOlder = useCallback(() => setLimit(l => l + PAGE), []);

  // Give the screens the list, the error, the counts of the whole inbox, and the actions.
  return { items, error, unread: counts.unread, total: counts.total, markRead, markAllRead, acknowledge, refresh, showOlder };
}
