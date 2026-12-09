// The button under a notification list that lists older notifications. It shows while some of the user's
// notifications are not listed yet. The Notifications page and the notification drawer both use it.

/** "Show older notifications (N more)", or nothing when every notification is listed. */
export default function OlderNotificationsButton({ shown, total, onShowOlder }: { shown: number; total: number; onShowOlder: () => void }) {
  // Every notification is listed: no button.
  if (total <= shown) return null;
  // The button, as wide as the list.
  return (
    // A click lists the next older notifications.
    <button type="button" onClick={onShowOlder}
            // A quiet full-width button, with the focus ring for keyboard users.
            className="w-full px-5 py-3 text-xs font-medium text-blue-600 hover:text-blue-700 hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500">
      {/* How many are not listed yet, with a thousands separator. */}
      Show older notifications ({(total - shown).toLocaleString('en-GB')} more)
    {/* End of the button. */}
    </button>
  );
}
