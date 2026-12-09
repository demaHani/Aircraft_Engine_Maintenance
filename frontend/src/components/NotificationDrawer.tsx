// The panel that slides in from the right when the bell in the top bar is clicked. It shows the same notification list as
// the Notifications page. Clicking the dark backdrop or pressing Escape closes it; clicking an engine or batch link
// navigates there through App.

// The close icon.
import { X } from 'lucide-react';
// The Notification type, the date formatter and the risk badge.
import type { Notification } from '../types';
// The timestamp formatter used for each notification.
import { formatTimestamp } from '../lib/format';
// The risk badge shown on each notification.
import RiskBadge from './RiskBadge';
// The shared accessible overlay: named for screen readers, focus kept inside, Escape closes it.
import Modal from './Modal';
// The button that lists older notifications.
import OlderNotificationsButton from './OlderNotificationsButton';

// The inputs: the notifications and the actions the drawer can call.
interface Props {
  notifications: Notification[]; // the newest notifications, newest first
  unread: number; // how many of all the user's notifications are unread
  total: number; // how many notifications the user has in all, listed or not
  onShowOlder: () => void; // lists more of the older notifications
  onClose: () => void; // closes the drawer
  onNavigateEngine?: (engineId: string) => void; // opens an engine's page
  onNavigateBatch?: (batchId: string) => void; // opens a batch on the Data Batches page
  onMarkRead: (id: string) => void; // marks one notification read
  onMarkAllRead: () => void; // marks every notification read
}

// The drawer component.
export default function NotificationDrawer({ notifications, unread, total, onShowOlder, onClose, onNavigateEngine, onNavigateBatch, onMarkRead, onMarkAllRead }: Props) {
  // The drawer: a full-screen layer with a dark backdrop on the left and the panel on the right.
  return (
    // The drawer is a dialog, named for screen readers: the dark backdrop fills the left (a click on it, or Escape,
    // closes the drawer) and the panel, 96 units wide, sits on the right.
    <Modal label="Notifications" onClose={onClose} layer="flex" backdrop="flex-1 bg-black/20" panel="w-96 bg-white shadow-2xl flex flex-col">
      {/* The panel header: the title, the unread count, and the close and mark-all buttons. */}
      <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200">
        {/* The title and the unread count. */}
        <div>
          {/* The panel title. */}
          <h2 className="text-sm font-semibold text-slate-800">Notifications</h2>
          {/* The unread count, shown only when there are unread items. */}
          {unread > 0 && (
            // The count sentence.
            <p className="text-xs text-slate-500 mt-0.5">{unread.toLocaleString('en-GB')} unread</p>
          )}
        {/* End of the drawer header. */}
        </div>
        {/* The header buttons. */}
        <div className="flex items-center gap-2">
          {/* The mark-all button, shown only when there are unread items. */}
          {unread > 0 && (
            // Marks every notification read.
            <button onClick={onMarkAllRead} className="text-[11px] text-blue-600 hover:text-blue-700 font-medium">Mark all read</button>
          )}
          {/* The close button with its icon. */}
          <button onClick={onClose} className="p-1.5 rounded hover:bg-slate-100 text-slate-500 transition-colors" aria-label="Close notifications">
            {/* The close icon. */}
            <X size={16} />
          {/* End of the close button. */}
          </button>
        {/* End of the header buttons. */}
        </div>
      {/* End of the drawer top. */}
      </div>
      {/* The scrollable list of notifications. */}
      <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
        {/* Show an empty message when there are no notifications, otherwise the list. */}
        {notifications.length === 0 ? (
          // The empty message.
          <div className="flex flex-col items-center justify-center h-full text-center px-6 py-12">
            {/* The short empty heading. */}
            <p className="text-sm text-slate-500 font-medium">No notifications</p>
            {/* The longer empty explanation. */}
            <p className="text-xs text-slate-400 mt-1">You have no notifications at this time.</p>
          {/* End of the empty-state box. */}
          </div>
        // When there are notifications, the list is shown instead.
        ) : (
          // One row per notification, keyed by its id.
          notifications.map(n => (
            // One row for each notification.
            <div
              // The key that tells React which notification this is.
              key={n.id}
              // Unread notifications get a light blue background.
              className={`px-5 py-3.5 ${!n.read ? 'bg-blue-50/40' : ''}`}
            // End of the row's attributes.
            >
              {/* The row content. */}
              <div className="flex items-start gap-3">
                {/* The text column. */}
                <div className="flex-1 min-w-0">
                  {/* The top line: the severity badge, the engine id, and an unread dot. */}
                  <div className="flex items-center gap-2 mb-1">
                    {/* The severity of the notification. */}
                    <RiskBadge risk={n.severity} size="sm" />
                    {/* The engine id, when the notification concerns an engine. */}
                    {n.engineId && (
                      // The engine the notification is about.
                      <span className="text-xs font-mono font-medium text-slate-700">{n.engineId}</span>
                    )}
                    {/* A small blue dot marks an unread notification. */}
                    {!n.read && <span className="w-1.5 h-1.5 rounded-full bg-blue-500 flex-shrink-0" />}
                  {/* End of the engine line. */}
                  </div>
                  {/* The message text. */}
                  <p className="text-xs text-slate-600 leading-relaxed">{n.event}</p>
                  {/* The time, and who acknowledged it when that has happened. */}
                  <p className="text-[10px] text-slate-400 mt-1.5">{formatTimestamp(n.timestamp)}{n.status === 'acknowledged' && n.acknowledgedBy ? ` · Acknowledged by ${n.acknowledgedBy}` : ''}</p>
                  {/* A linked notification marks itself read before asking App to open that engine's detail view. */}
                  {n.engineId && onNavigateEngine && (
                    // The link to the engine.
                    <button
                      // Open the engine page and mark the notification read when clicked.
                      onClick={() => {
                        // Mark this notification read first.
                        onMarkRead(n.id);
                        // Then open the engine.
                        onNavigateEngine(n.engineId!);
                        // Then close the drawer.
                        onClose();
                      }}
                      // The link button's style.
                      className="text-[11px] text-blue-600 hover:text-blue-700 mt-1.5 font-medium transition-colors"
                    // End of the link's attributes.
                    >
                      {/* The link text: open the engine's page. */}
                      View Engine →
                    {/* End of the engine link. */}
                    </button>
                  )}
                  {/* A link to the batch this notification belongs to. */}
                  {n.batchId && onNavigateBatch && (
                    // Marks it read, opens the batch, and closes the drawer.
                    <button
                      // Mark read, open the batch page, and close the drawer when clicked.
                      onClick={() => { onMarkRead(n.id); onNavigateBatch(n.batchId!); onClose(); }}
                      // The link button's style.
                      className="text-[11px] text-blue-600 hover:text-blue-700 mt-1.5 font-medium transition-colors"
                    // End of the batch link's attributes.
                    >
                      {/* The link text: open the batch's page. */}
                      View Batch {n.batchId} →
                    {/* End of the batch link. */}
                    </button>
                  )}
                  {/* A button to mark one unread notification read, without opening anything. */}
                  {!n.read && (
                    // Marks just this notification read.
                    <button
                      // Mark this notification as read when clicked.
                      onClick={() => onMarkRead(n.id)}
                      // The button's style.
                      className="text-[11px] text-slate-400 hover:text-slate-600 mt-1 ml-3 transition-colors"
                    // End of the mark-read button's attributes.
                    >
                      {/* The label of the mark-read button. */}
                      Mark read
                    {/* End of the mark-read button. */}
                    </button>
                  )}
                {/* End of the notification actions. */}
                </div>
              {/* End of the notification details. */}
              </div>
            {/* End of the notification row. */}
            </div>
          ))
        )}
        {/* The button that lists older notifications, while some are not listed. */}
        <OlderNotificationsButton shown={notifications.length} total={total} onShowOlder={onShowOlder} />
      {/* End of the list. */}
      </div>
    {/* End of the drawer. */}
    </Modal>
  );
}
