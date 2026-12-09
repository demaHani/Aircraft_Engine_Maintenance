// The application shell: owns the session, the navigation, and the shared notification state.
// Everything the screens display is fetched from the backend; nothing here is seeded.
//
// What is on screen: the sign-in page, a "checking your sign-in" message, or the main layout (Sidebar on the left, TopBar on
// top, one page in the middle, and the optional notification drawer). The signed-in user, the current page (view), and
// the selected engine or batch are kept in React state. The sign-in is an HttpOnly cookie the backend sets, so it
// survives a reload: on start, App asks the backend who is signed in. A rejected sign-in signs the user out at once,
// and a sign-in or sign-out in another tab of the browser (which shares the cookie) is followed here too.
//
// Navigation has no URL router: `view` is one of the AppView names in types.ts. The Sidebar calls navigate(view), and the
// <main> block shows the page whose condition matches. Each role has its own set of views.

// The React tools: state, effects, and stable callbacks.
import { useCallback, useEffect, useState } from 'react';
// The types of the views, roles and the signed-in user.
import type { AppView, Role, User } from './types';
// The API functions.
import { api } from './api/endpoints';
// The session helper: the handler for an ended sign-in, and the sign-in messages between tabs.
import { session } from './api/client';
// The hook that polls for notifications and tracks unread counts.
import { useNotifications } from './hooks/useNotifications';
// The engine-list filters: none at the start.
import { NO_FILTERS } from './lib/engines';
// The type of the engine-list filters.
import type { EngineFilters } from './lib/engines';

// The sign-in page and the layout components.
import LoginPage from './pages/LoginPage';
// The navigation sidebar.
import Sidebar from './components/Sidebar';
// The top bar with the title, the breadcrumb and the bell.
import TopBar from './components/TopBar';
// The notification drawer that slides in from the side.
import NotificationDrawer from './components/NotificationDrawer';
// The loading block shown while the app checks the sign-in.
import { LoadingBlock } from './components/AsyncState';
// The box that keeps a failing page's error inside the page area.
import PageErrorBoundary from './components/PageErrorBoundary';

// The pages, one per view group.
import FleetPage from './pages/engineer/FleetPage';
// The engine details page.
import EngineDetailsPage from './pages/EngineDetailsPage';
// The supervisor's fleet overview page.
import SupervisorDashboard from './pages/supervisor/SupervisorDashboard';
// The type of the fleet overview's tabs.
import type { OverviewTab } from './pages/supervisor/SupervisorDashboard';
// The supervisor's maintenance activity page.
import MaintenanceActivity from './pages/supervisor/MaintenanceActivity';
// The data batches page.
import DataBatchesPage from './pages/DataBatchesPage';
// The administrator's page: system overview, accounts and alert rules, one tab each.
import AdminDashboard from './pages/admin/AdminDashboard';
// The type of the administrator page's tabs.
import type { AdminTab } from './pages/admin/AdminDashboard';
// The notifications page.
import NotificationsPage from './pages/NotificationsPage';
// The reports page.
import ReportsPage from './pages/ReportsPage';

// The page title shown in the TopBar for every view.
const PAGE_TITLES: Record<AppView, string> = {
  // Engineer views.
  'engineer-fleet': 'Fleet',
  // The page title for the engineer's engine page.
  'engineer-engine': 'Fleet',
  // The page title for the engineer's notifications.
  'engineer-notifications': 'Notifications',
  // The page title for the engineer's reports.
  'engineer-reports': 'Reports',
  // Supervisor views.
  'supervisor-overview': 'Fleet Overview',
  // The page title for the supervisor's engine page.
  'supervisor-engine': 'Fleet Overview',
  // The page title for the supervisor's batches.
  'supervisor-batches': 'Data Batches',
  // The page title for the supervisor's maintenance activity.
  'supervisor-activity': 'Maintenance Activity',
  // The page title for the supervisor's reports.
  'supervisor-reports': 'Reports',
  // The page title for the supervisor's notifications.
  'supervisor-notifications': 'Notifications',
  // Administrator views.
  'admin-overview': 'System Overview',
  // The page title for the administrator's accounts.
  'admin-actors': 'Actor Management',
  // The page title for the administrator's alert rules.
  'admin-rules': 'Alert Rules',
  // The page title for the administrator's fleet.
  'admin-fleet': 'Fleet Overview',
  // The page title for the administrator's engine page.
  'admin-engine': 'Fleet Overview',
  // The page title for the administrator's batches.
  'admin-batches': 'Data Batches',
  // The page title for the administrator's reports.
  'admin-reports': 'Reports',
  // The page title for the administrator's notifications.
  'admin-notifications': 'Notifications',
};

// For each role: its start page, its fleet page, and its engine-details page.
const HOME: Record<Role, AppView> = { engineer: 'engineer-fleet', supervisor: 'supervisor-overview', admin: 'admin-overview' };
// The fleet page of each role.
const FLEET: Record<Role, AppView> = { engineer: 'engineer-fleet', supervisor: 'supervisor-overview', admin: 'admin-fleet' };
// The engine-details page of each role.
const ENGINE: Record<Role, AppView> = { engineer: 'engineer-engine', supervisor: 'supervisor-engine', admin: 'admin-engine' };
// Engineers investigate engines; batch records belong to supervisors (who upload) and administrators.
const BATCHES: Record<Role, AppView | null> = { engineer: null, supervisor: 'supervisor-batches', admin: 'admin-batches' };
// The administrator page's tab for each of its three menu items, and the menu item of each tab: choosing either one
// shows the same tab, with the matching menu highlight and page title.
const ADMIN_TABS: Partial<Record<AppView, AdminTab>> = { 'admin-overview': 'overview', 'admin-actors': 'actors', 'admin-rules': 'rules' };
// The menu item (view) of each administrator tab.
const ADMIN_VIEWS: Record<AdminTab, AppView> = { overview: 'admin-overview', actors: 'admin-actors', rules: 'admin-rules' };

// The root component: the whole application.
export default function App() {
  // The signed-in person, or null when nobody is signed in.
  const [user, setUser] = useState<User | null>(null);
  // True until the backend has said who is signed in on this browser (the page cannot read the HttpOnly cookie).
  const [restoring, setRestoring] = useState(true);
  // The page on screen; the engineer's fleet page is the starting value.
  const [view, setView] = useState<AppView>('engineer-fleet');
  // The engine whose details are open, or null.
  const [selectedEngineId, setSelectedEngineId] = useState<string | null>(null);
  // The batch to open on the Data Batches page, or null.
  const [selectedBatchId, setSelectedBatchId] = useState<string | null>(null);
  // True while the notification drawer is open.
  const [notifDrawerOpen, setNotifDrawerOpen] = useState(false);
  // The Fleet Overview's open tab and the engine-list filters (search text and risk level). App keeps them rather than
  // the pages, so they are still in place when a person opens an engine and comes back.
  const [overviewTab, setOverviewTab] = useState<OverviewTab>('overview');
  // The filters of the engine list: the engineers' Fleet page, or the All Engines tab of the Fleet Overview.
  const [engineFilters, setEngineFilters] = useState<EngineFilters>(NO_FILTERS);
  // The notification inbox; it is loaded and refreshed only while someone is signed in.
  const notifications = useNotifications(user !== null);

  // Called after a successful sign-in: remember the user and open that role's start page.
  const handleLogin = useCallback((loggedUser: User) => {
    // Keep the signed-in user.
    setUser(loggedUser);
    // Open the role's start page.
    setView(HOME[loggedUser.role]);
    // Clear any engine or batch selection from before.
    setSelectedEngineId(null);
    // Clear the selected batch after the navigation.
    setSelectedBatchId(null);
    // Start on the overview tab, with no engine-list filter.
    setOverviewTab('overview');
    // No search text or risk filter from an earlier session.
    setEngineFilters(NO_FILTERS);
  // This callback has no changing inputs, so it is created once.
  }, []);

  // Shows the sign-in page: nobody is signed in in this tab any more.
  const endSession = useCallback(() => {
    // Nobody is signed in now.
    setUser(null);
    // Close the drawer.
    setNotifDrawerOpen(false);
  // This callback has no changing inputs, so it is created once.
  }, []);

  // Sign out: the server ends the sign-in and deletes the cookie; then the sign-in page shows.
  const handleLogout = useCallback(async () => {
    // Signing out always succeeds on the server; if it cannot be reached, this tab shows the sign-in page anyway.
    try { await api.logout(); } catch { /* the server could not be reached; sign out here either way */ }
    // Return to the sign-in page.
    endSession();
  // Re-created only if endSession changes (it never does).
  }, [endSession]);

  // A rejected sign-in (expired, signed out elsewhere, account disabled, role changed) signs the user out immediately.
  useEffect(() => {
    // Register the handler that api/client.ts calls on a 401 answer.
    session.onExpired(endSession);
  // Registered once.
  }, [endSession]);

  // On start: ask the backend who is signed in on this browser (GET /api/auth/me), then stop checking.
  useEffect(() => {
    // A signed-in user opens their start page; nobody (or a server that cannot be reached) leaves the sign-in page.
    api.me().then(me => { if (me) handleLogin(me); }, () => { /* the sign-in page shows */ })
      // Either way, the check is over.
      .finally(() => setRestoring(false));
  // Runs once: handleLogin never changes.
  }, [handleLogin]);

  // Another tab of this browser signed in or out. The tabs share one sign-in, so this tab follows it. When the account
  // signed in now is not the one shown here (another account, another role, or nobody), the tab starts afresh, so
  // nothing of the previous account stays on screen: pages, inbox or half-filled forms.
  useEffect(() => session.onChangeElsewhere(() => {
    // Ask the backend who is signed in now.
    api.me().then(me => {
      // The same account, with the same role (or still nobody): nothing changed for this tab.
      if (me?.id === user?.id && me?.role === user?.role) return;
      // Otherwise reload: the restart asks the backend again and opens the sign-in page or the new account's start page.
      window.location.reload();
    // The server could not be reached: this tab notices at its next request.
    }, () => { /* nothing to change yet */ });
  // Listen again whenever the shown user changes, so the comparison uses the current one.
  }), [user]);

  // Opens a page from the sidebar, from its start: clears the batch selection, and the Fleet Overview item shows the
  // overview tab (so clicking it on the All Engines tab does something). "Back to Fleet" keeps the tab and filters instead.
  const navigate = useCallback((next: AppView) => {
    // Forget any batch chosen earlier.
    setSelectedBatchId(null);
    // The supervisor's dashboard opens on its overview tab; the list filters stay until the person clears them.
    setOverviewTab('overview');
    // Show the new page.
    setView(next);
  // This callback has no changing inputs, so it is created once.
  }, []);

  // Pages only report an engine or batch ID; App picks the view that belongs to the signed-in role.
  const navigateToEngine = useCallback((engineId: string) => {
    // Nobody is signed in: nothing to open.
    if (!user) return;
    // Remember the engine and show its details page for this role.
    setSelectedEngineId(engineId);
    // Open the start page of the person's role.
    setView(ENGINE[user.role]);
  // Re-run only when the signed-in user changes.
  }, [user]);

  // The batches page for this role, or null when the role has none.
  const batchesView = user ? BATCHES[user.role] : null;
  // Opens the batches page, optionally with one batch selected.
  const openBatches = useCallback((batchId?: string) => {
    // No batches page for this role: do nothing.
    if (!batchesView) return;
    // Remember the batch to open (or none) and show the page.
    setSelectedBatchId(batchId ?? null);
    // Open the batches page for the person's role.
    setView(batchesView);
  // Re-run only when the batches page changes.
  }, [batchesView]);

  // While the backend is asked who is signed in, show a loading message only.
  if (restoring) return <div className="min-h-screen" style={{ backgroundColor: '#f5f7fa' }}><LoadingBlock label="Checking your sign-in…" /></div>;
  // Nobody signed in: show the sign-in page.
  if (!user) return <LoginPage onLogin={handleLogin} />;

  // True when the page on screen is an engine-details page.
  const isEngineView = view === ENGINE[user.role];
  // The administrator page's tab when one of its three menu items is open; undefined on every other page.
  const adminTab = ADMIN_TABS[view];
  // The batch-opening action passed to the notifications, only when the role has a batches page.
  const onNavigateBatch = batchesView ? openBatches : undefined;
  // The same notification data and actions are given to the Notifications page.
  const notificationProps = {
    // The notification data and actions passed to the drawer.
    notifications: notifications.items,
    // The unread and total counts of the whole inbox.
    unread: notifications.unread, total: notifications.total,
    // The action that lists older notifications.
    onShowOlder: notifications.showOlder,
    // The notification error message.
    error: notifications.error,
    // The action that marks one notification as read.
    onMarkRead: notifications.markRead,
    // The action that marks every notification as read.
    onMarkAllRead: notifications.markAllRead,
    // The action that acknowledges an alert.
    onAcknowledge: notifications.acknowledge,
    // The action that opens an engine page from a notification.
    onNavigateEngine: navigateToEngine,
    // The action that opens a batch from a notification.
    onNavigateBatch,
  };

  // The main layout: sidebar, a top bar, the page, and the optional drawer.
  return (
    // The full-height row: sidebar on the left, the content on the right.
    <div className="flex h-screen overflow-hidden" style={{ backgroundColor: '#f5f7fa' }}>
      {/* The navigation column. */}
      <Sidebar role={user.role} currentView={view} onNavigate={navigate} onLogout={handleLogout} unreadCount={notifications.unread} />

      {/* The content column: the top bar and the page. */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        {/* The top bar: the title or breadcrumb, the bell and the user. */}
        <TopBar
          // The signed-in user shown in the bar.
          user={user}
          // The title of the current page.
          title={PAGE_TITLES[view]}
          // The breadcrumb, shown only on engine pages.
          breadcrumb={isEngineView ? [PAGE_TITLES[view]] : undefined}
          // The unread count for the bell.
          unreadCount={notifications.unread}
          // Open the notification drawer when the bell is clicked.
          onBellClick={() => setNotifDrawerOpen(true)}
          // The engine shown in the breadcrumb, when an engine page is open.
          engineId={isEngineView && selectedEngineId ? selectedEngineId : undefined}
        // End of the top bar's attributes.
        />

        {/* AppView is the single switch for page content. */}
        <main className="flex-1 overflow-auto">
          {/* A page that fails shows its error here while the menu keeps working; each page (and each engine or batch
              opened) gets a fresh box. The administrator's three tabs are one page, so they share one box. */}
          <PageErrorBoundary key={`${adminTab ? 'admin' : view}|${selectedEngineId ?? ''}|${selectedBatchId ?? ''}`}>
            {/* The engine details page, when an engine is selected for this role. */}
            {isEngineView && selectedEngineId && (
              // Show the engine details page when an engine is open.
              <EngineDetailsPage
                // The key that resets the engine page when a different engine is chosen.
                key={selectedEngineId}
                // The engine shown on the page.
                engineId={selectedEngineId}
                // The signed-in person's role.
                role={user.role}
                // Return to the fleet page for the person's role.
                onBack={() => setView(FLEET[user.role])}
                // Refresh the notifications after the engine changes.
                onChanged={notifications.refresh}
              // End of the engine page's attributes.
              />
            )}

            {/* The engineer's fleet page. */}
            {view === 'engineer-fleet' && <FleetPage filters={engineFilters} onFiltersChange={setEngineFilters} onSelectEngine={navigateToEngine} />}
            {/* The supervisor's overview and the administrator's fleet page share one dashboard. */}
            {(view === 'supervisor-overview' || view === 'admin-fleet') && (
              // Show the supervisor's fleet overview.
              <SupervisorDashboard role={user.role} onSelectEngine={navigateToEngine} onOpenBatches={openBatches}
                                   // The open tab and the engine-list filters, kept here.
                                   tab={overviewTab} onTabChange={setOverviewTab} filters={engineFilters} onFiltersChange={setEngineFilters}
                                   // Refresh the notifications when the fleet job finishes.
                                   onJobFinished={notifications.refresh} />
            )}
            {/* The Data Batches page, keyed so a different selected batch starts a fresh page. */}
            {(view === 'supervisor-batches' || view === 'admin-batches') && (
              // The key that resets the batches page when a different batch is chosen.
              <DataBatchesPage key={selectedBatchId ?? 'all'} role={user.role} initialBatchId={selectedBatchId}
                               // Refresh the fleet when a batch changes.
                               onSelectEngine={navigateToEngine} onFleetChanged={notifications.refresh} />
            )}
            {/* The supervisor's maintenance activity page. */}
            {view === 'supervisor-activity' && <MaintenanceActivity onSelectEngine={navigateToEngine} />}
            {/* The reports page, the same for every role. */}
            {(view === 'engineer-reports' || view === 'supervisor-reports' || view === 'admin-reports') && (
              // Show the reports page.
              <ReportsPage onSelectEngine={navigateToEngine} />
            )}
            {/* The administrator's page on the tab of the chosen menu item; switching tabs keeps the page (and its loaded
                accounts and open forms) and moves the menu highlight and the title along. */}
            {adminTab && <AdminDashboard tab={adminTab} onTabChange={tab => navigate(ADMIN_VIEWS[tab])} currentUser={user} />}
            {/* Any notifications view shows the full inbox. */}
            {view.endsWith('-notifications') && <NotificationsPage {...notificationProps} />}
          {/* End of the error box. */}
          </PageErrorBoundary>
        {/* End of the main content area. */}
        </main>
      {/* End of the shell. */}
      </div>

      {/* The notification drawer, shown only while it is open. */}
      {notifDrawerOpen && (
        // The notification drawer, shown when the bell is clicked.
        <NotificationDrawer
          // The notifications shown in the drawer, the counts of the whole inbox, and the action that lists older ones.
          notifications={notifications.items} unread={notifications.unread} total={notifications.total} onShowOlder={notifications.showOlder}
          // Close the drawer.
          onClose={() => setNotifDrawerOpen(false)}
          // Open an engine page from the drawer.
          onNavigateEngine={navigateToEngine}
          // The action that opens a batch from the drawer.
          onNavigateBatch={onNavigateBatch}
          // Mark one notification as read from the drawer.
          onMarkRead={notifications.markRead}
          // Mark every notification as read from the drawer.
          onMarkAllRead={notifications.markAllRead}
        // End of the drawer's attributes.
        />
      )}
    {/* End of the app. */}
    </div>
  );
}
