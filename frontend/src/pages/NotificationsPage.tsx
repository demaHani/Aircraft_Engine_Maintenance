// The full notification inbox: severity, engine or batch link, message, time, read or unread, and an Acknowledge button
// for open alerts. The data and actions come from hooks/useNotifications.ts through App.tsx.

// The React state hook.
import { useState } from 'react';
// The icons: bell, double tick (mark all read), and the single tick (acknowledged).
import { Bell, CheckCheck, CheckCircle2 } from 'lucide-react';
// The Notification type, the date formatter, the risk badge, and the small error box.
import type { Notification } from '../types';
// The date formatter.
import { formatTimestamp } from '../lib/format';
// The risk badge for each notification.
import RiskBadge from '../components/RiskBadge';
// The inline error box.
import { InlineError } from '../components/AsyncState';
// The button that lists older notifications.
import OlderNotificationsButton from '../components/OlderNotificationsButton';

// The inputs: the inbox, its error, and the actions the page can take.
interface Props {
  notifications: Notification[]; // the signed-in user's newest alert deliveries, newest first
  unread: number; // how many of all the user's notifications are unread
  total: number; // how many notifications the user has in all, listed or not
  onShowOlder: () => void; // lists more of the older notifications
  error: string | null; // the message of a failed inbox load, or null
  onNavigateEngine?: (engineId: string) => void; // opens an engine's page
  onNavigateBatch?: (batchId: string) => void; // batch summaries, for roles that can open batch records
  onMarkRead: (id: string) => void; // marks one notification read
  onMarkAllRead: () => void; // marks every notification read
  onAcknowledge: (alertId: string) => Promise<void>; // acknowledges an alert on the server
}

// The page component.
export default function NotificationsPage({ notifications, unread, total, onShowOlder, error, onNavigateEngine, onNavigateBatch, onMarkRead, onMarkAllRead, onAcknowledge }: Props) {
  // The alert whose acknowledgement is being sent, or null.
  const [busyAlert, setBusyAlert] = useState<string | null>(null);
  // The message of a failed acknowledgement, or null.
  const [ackError, setAckError] = useState<string | null>(null);

  // Acknowledge one alert: show that it is busy, send the request, and report any failure.
  const acknowledge = async (alertId: string) => {
    // Mark this alert as busy and clear any old error.
    setBusyAlert(alertId);
    // Clear any earlier acknowledge error first.
    setAckError(null);
    // The request may fail, so it is inside a try block.
    try {
      // Send the acknowledgement.
      await onAcknowledge(alertId);
    // If acknowledging fails, catch the error and show it.
    } catch (err) {
      // Show why it failed.
      setAckError(err instanceof Error ? err.message : 'The alert could not be acknowledged.');
    // Whatever happens, the busy marker is cleared.
    } finally {
      // The alert is no longer busy.
      setBusyAlert(null);
    }
  };

  // The page: a heading with counts, the messages, then the list or the empty message.
  return (
    // The page container with padding and a narrow maximum width.
    <div className="p-6 space-y-4 max-w-2xl">
      {/* The heading row: the title with counts, and the mark-all button when there are unread items. */}
      <div className="flex items-center justify-between">
        {/* The title and the counts. */}
        <div>
          {/* The page heading. */}
          <h2 className="text-sm font-semibold text-slate-800">Notifications</h2>
          {/* The unread and total counts of the whole inbox. */}
          <p className="text-xs text-slate-500 mt-0.5">{unread.toLocaleString('en-GB')} unread · {total.toLocaleString('en-GB')} total</p>
        {/* End of the heading block. */}
        </div>
        {/* The mark-all button, shown only when something is unread. */}
        {unread > 0 && (
          // The button that marks every notification as read.
          <button onClick={onMarkAllRead} className="flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:text-blue-700">
            {/* The double-tick icon and the label. */}
            <CheckCheck size={13} /> Mark all as read
          {/* End of the mark-all button. */}
          </button>
        )}
      {/* End of the header row. */}
      </div>

      {/* The inbox load error, when there is one. */}
      {error && <InlineError message={error} />}
      {/* The acknowledgement error, when there is one. */}
      {ackError && <InlineError message={ackError} />}

      {/* The empty message, or the list of notifications. */}
      {notifications.length === 0 ? (
        // The empty box with a bell icon and two lines of text.
        <div className="bg-white border border-slate-200 rounded-lg flex flex-col items-center justify-center py-16 text-center">
          {/* The bell icon. */}
          <Bell size={32} className="text-slate-300 mb-3" />
          {/* The heading. */}
          <p className="text-sm text-slate-500 font-medium">No notifications</p>
          {/* The explanation. */}
          <p className="text-xs text-slate-400 mt-1">You have no notifications at this time.</p>
        {/* The empty-state box. */}
        </div>
      // Otherwise show the list.
      ) : (
        // The list box; each notification is one row.
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden divide-y divide-slate-100">
          {/* One row per notification, keyed by its id. */}
          {notifications.map(n => (
            // The row; unread rows have a faint blue background.
            <div key={n.id} className={`px-5 py-4 ${!n.read ? 'bg-blue-50/40' : ''}`}>
              {/* The top line: severity, engine id, system tag and unread dot. */}
              <div className="flex items-center gap-2 mb-1.5">
                {/* The severity badge. */}
                <RiskBadge risk={n.severity} size="sm" />
                {/* The engine id, when the notification concerns an engine. */}
                {n.engineId && <span className="font-mono text-xs font-semibold text-slate-700">{n.engineId}</span>}
                {/* A tag for system notices: "Batch summary" or "System". */}
                {n.kind === 'system' && (
                  // The tag that says whether this is a batch summary or a system event.
                  <span className="text-[10px] uppercase tracking-wide text-slate-500 border border-slate-200 rounded px-1.5 py-0.5">
                    {/* The tag text. */}
                    {n.batchId ? 'Batch summary' : 'System'}
                  {/* End of the tag. */}
                  </span>
                )}
                {/* A blue dot for an unread notification. */}
                {!n.read && <span className="w-1.5 h-1.5 rounded-full bg-blue-500 flex-shrink-0" />}
              {/* End of the notification's text block. */}
              </div>
              {/* The message text. */}
              <p className="text-sm text-slate-700 leading-relaxed">{n.event}</p>
              {/* The time it was raised. */}
              <p className="text-xs text-slate-400 mt-1.5">{formatTimestamp(n.timestamp)}</p>
              {/* The row of actions. */}
              <div className="flex items-center gap-3 mt-2">
                {/* The link to the engine, which also marks the notification read. */}
                {n.engineId && onNavigateEngine && (
                  // The button that opens the engine's page.
                  <button
                    // Mark as read, then open the engine.
                    onClick={() => { onMarkRead(n.id); onNavigateEngine(n.engineId!); }}
                    // The link button's style.
                    className="text-xs text-blue-600 hover:text-blue-700 font-medium transition-colors"
                  // End of the engine link's attributes.
                  >
                    {/* The link text: View Engine. */}
                    View Engine →
                  {/* End of the engine link. */}
                  </button>
                )}
                {/* The link to the batch, which also marks the notification read. */}
                {n.batchId && onNavigateBatch && (
                  // The button that opens the batch's page.
                  <button
                    // Mark as read, then open the batch.
                    onClick={() => { onMarkRead(n.id); onNavigateBatch(n.batchId!); }}
                    // The link button's style.
                    className="text-xs text-blue-600 hover:text-blue-700 font-medium transition-colors"
                  // End of the batch link's attributes.
                  >
                    {/* The link text with the batch identifier. */}
                    View Batch {n.batchId} →
                  {/* End of the batch link. */}
                  </button>
                )}
                {/* An open alert shows an Acknowledge button; an acknowledged one shows who did it and when. */}
                {n.status === 'open' ? (
                  // The button that acknowledges the alert.
                  <button
                    // Acknowledge the alert when clicked.
                    onClick={() => void acknowledge(n.alertId)}
                    // Disable the button while this alert is being acknowledged.
                    disabled={busyAlert === n.alertId}
                    // The button's style.
                    className="text-xs font-medium text-slate-700 border border-slate-200 rounded px-2 py-0.5 hover:bg-slate-50 disabled:opacity-60"
                  // End of the acknowledge button's attributes.
                  >
                    {/* The button text, changing while the request runs. */}
                    {busyAlert === n.alertId ? 'Acknowledging…' : 'Acknowledge'}
                  {/* End of the acknowledge button. */}
                  </button>
                // When the alert is already acknowledged, show who did it and when.
                ) : (
                  // The acknowledged note.
                  <span className="flex items-center gap-1 text-xs text-green-700">
                    {/* The check icon, the person's name and the time. */}
                    <CheckCircle2 size={12} /> Acknowledged by {n.acknowledgedBy} · {formatTimestamp(n.acknowledgedAt)}
                  {/* End of the acknowledged note. */}
                  </span>
                )}
                {/* A button to mark an unread notification read. */}
                {!n.read && (
                  // The button that marks this notification as read.
                  <button onClick={() => onMarkRead(n.id)} className="text-xs text-slate-400 hover:text-slate-600 transition-colors">
                    {/* The label of the mark-as-read button. */}
                    Mark as read
                  {/* End of the mark-as-read button. */}
                  </button>
                )}
              {/* End of the action area. */}
              </div>
            {/* End of the notification row. */}
            </div>
          ))}
          {/* The button that lists older notifications, while some are not listed. */}
          <OlderNotificationsButton shown={notifications.length} total={total} onShowOlder={onShowOlder} />
        {/* End of the list. */}
        </div>
      )}
    {/* End of the page. */}
    </div>
  );
}
