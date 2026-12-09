// The left navigation column. It shows only the pages of the signed-in user's role, highlights the current one,
// shows the unread-notification count, and holds the sign-out button. Clicking an item calls onNavigate(view);
// App.tsx then switches the page.

// The icons for the navigation items, the logo and the sign-out button.
import {
  // The dashboard icon from the icon library.
  LayoutDashboard,
  // The layers icon, used for the fleet.
  Layers,
  // The bell icon, used for notifications.
  Bell,
  // The file icon, used for reports.
  FileText,
  // The users icon, used for accounts.
  Users,
  // The settings icon, used for system overview.
  Settings,
  // The log-out icon.
  LogOut,
  // The activity icon, used for maintenance.
  Activity,
  // The database icon, used for data batches.
  DatabaseZap,
  // The shield icon, used for the alert rules.
  ShieldAlert,
// The icon library the names above come from.
} from 'lucide-react';
// The page keys and the role type.
import type { AppView, Role } from '../types';

// One entry in the navigation: its text, its icon, and the page it opens.
interface NavItem {
  // The text shown on the menu item.
  label: string;
  // The icon shown beside the text.
  icon: React.ReactNode;
  // The screen the item opens.
  view: AppView;
}

// The navigation entries of a role. The role decides which pages are available; App changes the active page.
function getNavItems(role: Role): NavItem[] {
  // Engineers see the fleet, notifications and reports.
  if (role === 'engineer') {
    // The three engineer entries.
    return [
      // The engineer's fleet menu item.
      { label: 'Fleet', icon: <Layers size={16} />, view: 'engineer-fleet' },
      // The engineer's notifications menu item.
      { label: 'Notifications', icon: <Bell size={16} />, view: 'engineer-notifications' },
      // The engineer's reports menu item.
      { label: 'Reports', icon: <FileText size={16} />, view: 'engineer-reports' },
    ];
  }
  // Supervisors see the overview, batches, maintenance activity, reports and notifications.
  if (role === 'supervisor') {
    // The five supervisor entries.
    return [
      // The supervisor's fleet overview menu item.
      { label: 'Fleet Overview', icon: <LayoutDashboard size={16} />, view: 'supervisor-overview' },
      // The supervisor's data batches menu item.
      { label: 'Data Batches', icon: <DatabaseZap size={16} />, view: 'supervisor-batches' },
      // The supervisor's maintenance activity menu item.
      { label: 'Maintenance Activity', icon: <Activity size={16} />, view: 'supervisor-activity' },
      // The supervisor's reports menu item.
      { label: 'Reports', icon: <FileText size={16} />, view: 'supervisor-reports' },
      // The supervisor's notifications menu item.
      { label: 'Notifications', icon: <Bell size={16} />, view: 'supervisor-notifications' },
    ];
  }
  // admin: manages the platform; fleet, batches and reports are read-only for this role
  // The seven administrator entries.
  return [
    // The administrator's system overview menu item.
    { label: 'System Overview', icon: <Settings size={16} />, view: 'admin-overview' },
    // The administrator's account management menu item.
    { label: 'Actor Management', icon: <Users size={16} />, view: 'admin-actors' },
    // The administrator's alert rules and alert log menu item.
    { label: 'Alert Rules', icon: <ShieldAlert size={16} />, view: 'admin-rules' },
    // The administrator's fleet overview menu item.
    { label: 'Fleet Overview', icon: <LayoutDashboard size={16} />, view: 'admin-fleet' },
    // The administrator's data batches menu item.
    { label: 'Data Batches', icon: <DatabaseZap size={16} />, view: 'admin-batches' },
    // The administrator's reports menu item.
    { label: 'Reports', icon: <FileText size={16} />, view: 'admin-reports' },
    // The administrator's notifications menu item.
    { label: 'Notifications', icon: <Bell size={16} />, view: 'admin-notifications' },
  ];
}

// The fleet pages: when one of these or an engine detail is open, the fleet item stays highlighted.
const FLEET_VIEWS: AppView[] = ['engineer-fleet', 'supervisor-overview', 'admin-fleet'];

// The inputs: the role, the current page, and the actions for navigation, sign-out and the unread count.
interface Props {
  role: Role; // who is signed in
  currentView: AppView; // the page on screen
  onNavigate: (view: AppView) => void; // switches to another page
  onLogout: () => void; // signs out
  unreadCount: number; // the count shown on the notifications item
}

// The notifications page key for each role, used to place the unread badge.
const NOTIFICATION_VIEW: Record<Role, string> = {
  // Engineers' notifications page.
  engineer: 'engineer-notifications',
  // Supervisors' notifications page.
  supervisor: 'supervisor-notifications',
  // Administrators' notifications page.
  admin: 'admin-notifications',
};

// The sidebar component.
export default function Sidebar({ role, currentView, onNavigate, onLogout, unreadCount }: Props) {
  // The navigation items for this role.
  const items = getNavItems(role);

  // The sidebar: the logo, the navigation list, and the sign-out button.
  return (
    // The column: fixed width, full height, dark navy.
    <aside className="w-56 flex-shrink-0 flex flex-col" style={{ backgroundColor: '#0b1f33', minHeight: '100vh' }}>
      {/* Logo */}
      <div className="px-5 py-5 border-b" style={{ borderColor: '#1a3148' }}>
        {/* The logo icon and the product name. */}
        <div className="flex items-center gap-2.5">
          {/* The blue square with the activity icon. */}
          <div className="w-6 h-6 rounded flex items-center justify-center flex-shrink-0" style={{ backgroundColor: '#1d4ed8' }}>
            {/* The activity icon in white. */}
            <Activity size={14} className="text-white" />
          {/* End of the logo area. */}
          </div>
          {/* The name and the tagline. */}
          <div>
            {/* The product name. */}
            <p className="text-white font-semibold text-sm tracking-tight leading-none">AeroGuard</p>
            {/* The tagline. */}
            <p className="text-[9px] mt-0.5 leading-none" style={{ color: '#5b8ab8' }}>ENGINE HEALTH PLATFORM</p>
          {/* End of the user area. */}
          </div>
        {/* End of the user details. */}
        </div>
      {/* End of the sidebar's top part. */}
      </div>

      {/* Nav */}
      {/* The list of navigation buttons. */}
      <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto">
        {/* One button per item for this role. */}
        {items.map(item => {
          // True when this item is exactly the current page.
          const isExactActive = currentView === item.view;
          // True when this item is the notifications page for the role.
          const isNotif = item.view === NOTIFICATION_VIEW[role];

          // Detail views belong to the fleet workflow, so keep its parent navigation item highlighted.
          // True while an engine detail page is open.
          const isEngineDetailView = currentView.endsWith('-engine');
          // Highlighted when it is the current page, or when it is the fleet item during an engine detail view.
          const highlighted = isExactActive || (isEngineDetailView && FLEET_VIEWS.includes(item.view));

          // The button for this item.
          return (
            // One button for each menu item the role may see.
            <button
              // The key that tells React which item this is.
              key={item.view}
              // Open the page of this item when clicked.
              onClick={() => onNavigate(item.view)}
              // The button's layout and text style.
              className={`w-full flex items-center gap-3 px-3 py-2 rounded text-sm transition-all ${
                // Highlighted items are white and bold.
                highlighted
                  // The highlighted item's text style.
                  ? 'text-white font-medium'
                  // The other items' text style.
                  : 'font-normal hover:text-white'
              }`}
              // The inline colours of the item.
              style={{
                // The background colour: dark blue when highlighted.
                backgroundColor: highlighted ? '#1a3148' : 'transparent',
                // The text colour: white when highlighted.
                color: highlighted ? '#fff' : '#7ba7c7',
              }}
            // End of the button's attributes.
            >
              {/* The icon of the item. */}
              <span className="flex-shrink-0">{item.icon}</span>
              {/* The text of the item. */}
              <span className="flex-1 text-left">{item.label}</span>
              {/* App derives this count from notification state; only the notification destination shows it here. */}
              {isNotif && unreadCount > 0 && (
                // The red count pill.
                <span className="text-[10px] font-semibold bg-red-500 text-white rounded-full px-1.5 py-0.5 leading-none">
                  {/* The number of unread notifications. */}
                  {unreadCount}
                {/* End of the unread count. */}
                </span>
              )}
            {/* End of the menu button. */}
            </button>
          );
        })}
      {/* End of the menu list. */}
      </nav>

      {/* Logout */}
      {/* The sign-out area at the bottom. */}
      <div className="px-3 py-4 border-t" style={{ borderColor: '#1a3148' }}>
        {/* The sign-out button; it changes colour when the mouse is over it. */}
        <button
          // Sign out when the button is clicked.
          onClick={onLogout}
          // The layout and text style of the sign-out button.
          className="w-full flex items-center gap-3 px-3 py-2 rounded text-sm transition-colors"
          // The sign-out text colour.
          style={{ color: '#7ba7c7' }}
          // Highlight the sign-out button on mouse over.
          onMouseEnter={e => { e.currentTarget.style.color = '#fff'; e.currentTarget.style.backgroundColor = '#1a3148'; }}
          // Remove the highlight when the mouse leaves.
          onMouseLeave={e => { e.currentTarget.style.color = '#7ba7c7'; e.currentTarget.style.backgroundColor = 'transparent'; }}
        // End of the sign-out button's attributes.
        >
          {/* The sign-out icon. */}
          <LogOut size={15} />
          {/* The button label. */}
          <span>Log Out</span>
        {/* End of the sign-out button. */}
        </button>
      {/* End of the sidebar footer. */}
      </div>
    {/* End of the sidebar. */}
    </aside>
  );
}
