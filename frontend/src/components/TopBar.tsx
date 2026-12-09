// The bar at the top of every signed-in page: the page title or breadcrumb on the left, and the user's name, role and
// the notification bell (with the unread count) on the right. App supplies the values.

// The bell and the breadcrumb separator icons.
import { Bell, ChevronRight } from 'lucide-react';
// The User type, and the readable role names.
import type { User } from '../types';
// The helper that gives the readable role name shown beside the user.
import { ROLE_LABELS } from '../lib/roles';

// The inputs: who is signed in, the page title, an optional breadcrumb, the unread count and the bell action.
interface Props {
  user: User; // the signed-in person
  title: string; // the page title, used when there is no breadcrumb
  breadcrumb?: string[]; // the path of a detail page, for example ["Fleet", "Engine"]
  unreadCount: number; // how many notifications are unread
  onBellClick: () => void; // opens the notification drawer
  engineId?: string; // the engine shown at the end of a breadcrumb, if any
}

// The top bar component.
export default function TopBar({ user, title, breadcrumb, unreadCount, onBellClick, engineId }: Props) {
  // The header: a left part for the title and the right part for the bell and the user.
  return (
    // The header bar with a fixed height and a bottom border.
    <header className="h-12 flex items-center justify-between px-6 border-b border-slate-200 bg-white flex-shrink-0">
      {/* The left part: the title or breadcrumb. */}
      <div className="flex items-center gap-2 min-w-0">
        {/* Detail pages use breadcrumbs; ordinary pages use their mapped title, both supplied by App's active view. */}
        {breadcrumb && breadcrumb.length > 0 ? (
          // The breadcrumb row.
          <div className="flex items-center gap-1.5 text-sm min-w-0">
            {/* One crumb per entry; the last one is shown in bold. */}
            {breadcrumb.map((crumb, i) => (
              // One crumb, keyed by its position.
              <span key={i} className="flex items-center gap-1.5 min-w-0">
                {/* A separator arrow before every crumb except the first. */}
                {i > 0 && <ChevronRight size={12} className="text-slate-400 flex-shrink-0" />}
                {/* The crumb text; the last crumb is darker and bolder. */}
                <span className={`${i === breadcrumb.length - 1 ? 'text-slate-800 font-medium' : 'text-slate-500'} truncate`}>
                  {/* The breadcrumb text: the page name shown in the bar. */}
                  {crumb}
                {/* End of the breadcrumb text. */}
                </span>
              {/* End of the breadcrumb trail. */}
              </span>
            ))}
            {/* The engine id at the end, when one is shown. */}
            {engineId && (
              // The engine crumb with its arrow.
              <span className="flex items-center gap-1.5">
                {/* The separator arrow. */}
                <ChevronRight size={12} className="text-slate-400 flex-shrink-0" />
                {/* The engine id, in monospace. */}
                <span className="font-mono text-slate-800 font-semibold text-sm">{engineId}</span>
              {/* End of the second breadcrumb part. */}
              </span>
            )}
          {/* End of the breadcrumb row. */}
          </div>
        // When there is no breadcrumb, the alternative content is shown.
        ) : (
          // Ordinary pages show their title.
          <h1 className="text-sm font-semibold text-slate-800">{title}</h1>
        )}
      {/* End of the left side of the bar. */}
      </div>
      {/* The right part: the bell and the user. */}
      <div className="flex items-center gap-4 flex-shrink-0">
        {/* The bell button, which opens the notification drawer. */}
        <button
          // The handler that opens the notification drawer when the bell is clicked.
          onClick={onBellClick}
          // The button shows only an icon, so screen readers get its name here, with the unread count.
          aria-label={unreadCount > 0 ? `Notifications, ${unreadCount} unread` : 'Notifications'}
          // The bell button's layout, hover colours and transition.
          className="relative p-1.5 rounded hover:bg-slate-100 text-slate-500 hover:text-slate-700 transition-colors"
        // End of the bell's attributes.
        >
          {/* The bell icon. */}
          <Bell size={16} />
          {/* This badge mirrors the Sidebar count because both receive the same derived value from App. */}
          {unreadCount > 0 && (
            // The red count badge; it shows 9+ when there are more than nine.
            <span className="absolute -top-0.5 -right-0.5 w-4 h-4 bg-red-500 text-white text-[9px] font-bold rounded-full flex items-center justify-center leading-none">
              {/* The unread count: 9+ when more than nine are unread. */}
              {unreadCount > 9 ? '9+' : unreadCount}
            {/* End of the unread badge. */}
            </span>
          )}
        {/* End of the bell button. */}
        </button>
        {/* The signed-in person: an initial circle, the name and the role. */}
        <div className="flex items-center gap-2.5 border-l border-slate-200 pl-4">
          {/* The circle with the first letter of the name. */}
          <div className="w-7 h-7 rounded-full flex items-center justify-center text-white text-xs font-semibold" style={{ backgroundColor: '#1d4ed8' }}>
            {/* The first letter of the user's name, shown as the avatar. */}
            {user.name.charAt(0)}
          {/* End of the avatar. */}
          </div>
          {/* The name and the role under it. */}
          <div className="leading-tight">
            {/* The person's name. */}
            <p className="text-xs font-semibold text-slate-800">{user.name}</p>
            {/* The readable role name. */}
            <p className="text-[10px] text-slate-500">{ROLE_LABELS[user.role]}</p>
          {/* End of the user details. */}
          </div>
        {/* End of the user area. */}
        </div>
      {/* End of the right side of the bar. */}
      </div>
    {/* End of the top bar. */}
    </header>
  );
}
