// The administrator's pages.
//   System Overview    Platform Status card, account counts, role distribution, recent account activity.
//   Actor Management   create accounts (the role must be chosen explicitly), edit name, e-mail, role or password, and enable
//                      or disable accounts. A reminder appears while no active supervisor exists (only supervisors upload
//                      data). The backend refuses unsafe changes (for example disabling the last administrator) and its
//                      message is shown.
//   Alert rules        enable or disable a rule, change its threshold, minimum risk and recipient roles (PATCH /api/alert-rules/<id>).

// The React tools: a unique id generator, and state.
import { useId, useState } from 'react';
// The icons used on buttons, notices and rows.
import { Plus, X, CheckCircle2, UserCheck, UserX, Pencil, AlertTriangle } from 'lucide-react';
// The types for rules, roles and users.
import type { AlertRule, Role, User } from '../../types';
// The API functions and the new-user shape.
import { api, type NewUser } from '../../api/endpoints';
// The loader hook, the date formatter, the role names and duties, and the shared display pieces.
import { useAsync } from '../../hooks/useAsync';
// The date formatter for the last access and creation times, and "1 account" or "3 accounts".
import { countLabel, formatTimestamp } from '../../lib/format';
// The role list, the role duties and the role names.
import { ROLES, ROLE_DUTIES, ROLE_LABELS } from '../../lib/roles';
// The error, inline error and loading boxes.
import { ErrorBlock, InlineError, LoadingBlock } from '../../components/AsyncState';
// The status card and the alert log, which are part of this page.
import SystemStatusCard from './SystemStatusCard';
// The alert log section shown on the alerts tab.
import AlertLog from './AlertLog';
// The shared accessible dialog: named for screen readers, focus kept inside, Escape closes it.
import Modal from '../../components/Modal';

// The three tabs of the page. Each is also a menu item, so App keeps the tab: the sidebar, the page title and the tab
// always agree.
export type AdminTab = 'overview' | 'actors' | 'rules';
// A pending enable or disable request waiting for confirmation, or null.
type ConfirmAction = { type: 'disable' | 'enable'; userId: string } | null;
// The role starts unset: each role grants different pages, so the administrator always chooses it explicitly.
type CreateForm = Omit<NewUser, 'role'> & { role: Role | ''; email: string };
// The empty values of the create-account form.
const EMPTY_FORM: CreateForm = { name: '', username: '', password: '', email: '', role: '', status: 'Active' };

// The values of the edit-account form.
interface EditForm { name: string; email: string; role: Role; password: string }

// AdminDashboard loads accounts and alert rules from the backend and passes them to the overview, actor and rule screens.
export default function AdminDashboard({ tab, onTabChange, currentUser }: {
  // The tab on screen, kept by App.
  tab: AdminTab;
  // Switches the tab (App then updates the menu highlight and the page title too).
  onTabChange: (tab: AdminTab) => void;
  // The signed-in administrator.
  currentUser: User;
}) {
  // The tab on screen, under the name the rest of this component uses.
  const view = tab;
  // The account list, loaded once.
  const users = useAsync(api.users);
  // True while the create-account form is open.
  const [showCreate, setShowCreate] = useState(false);
  // The account being edited, or null.
  const [editing, setEditing] = useState<User | null>(null);
  // The enable or disable request waiting for confirmation, or null.
  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  // A short success message shown for a few seconds, or null.
  const [notice, setNotice] = useState<string | null>(null);
  // The message of a failed status change, or null.
  const [actionError, setActionError] = useState<string | null>(null);

  // The values typed in the create-account form.
  const [form, setForm] = useState<CreateForm>(EMPTY_FORM);
  // The message of a failed create, or an empty text.
  const [formError, setFormError] = useState('');
  // True while the create request is running.
  const [saving, setSaving] = useState(false);

  // Show a success message, and remove it after three seconds.
  const flash = (message: string) => { setNotice(message); window.setTimeout(() => setNotice(null), 3000); };
  // Put an updated account into the list in place of the old one.
  const replaceUser = (updated: User) =>
    // Replace the changed account in the list, keeping the others.
    users.setData(prev => (prev ?? []).map(u => (u.id === updated.id ? updated : u)));

  // Create an account from the form.
  const handleCreate = async (e: React.FormEvent) => {
    // Stop the browser from reloading the page.
    e.preventDefault();
    // The chosen role, read once.
    const { role } = form;
    // Every required field must be filled and a role chosen.
    if (!form.name.trim() || !form.username.trim() || !form.password.trim() || !role) {
      // Require every field before creating an account.
      setFormError('Name, username, password and role are required.');
      // Stop here: the form is not sent.
      return;
    }
    // Show the saving state and clear any old error.
    setSaving(true);
    // Clear any earlier form error.
    setFormError('');
    // The request may fail, so it is inside a try block.
    try {
      // Create the account with the trimmed values; an empty e-mail is sent as nothing.
      const created = await api.createUser({ ...form, role, name: form.name.trim(), username: form.username.trim(), email: form.email.trim() || undefined });
      // Add the new account to the list.
      users.setData(prev => [...(prev ?? []), created]);
      // Clear the form and close it.
      setForm(EMPTY_FORM);
      // Close the create form after a successful save.
      setShowCreate(false);
      // Confirm the creation.
      flash('Actor account created successfully.');
    // If saving fails, catch the error and show it.
    } catch (err) {
      // Show why it failed.
      setFormError(err instanceof Error ? err.message : 'The account could not be created.');
    // Whatever happens, stop the saving state.
    } finally {
      // The saving state ends.
      setSaving(false);
    }
  };

  // Save the changes made in the edit dialog; only the fields that really changed are sent.
  const handleEdit = async (target: User, changes: EditForm) => {
    // The request body, filled in below.
    const body: Parameters<typeof api.updateUser>[1] = {};
    // Send the name only when it changed.
    if (changes.name.trim() !== target.name) body.name = changes.name.trim();
    // Send the e-mail only when it changed; an empty value means "no e-mail".
    if ((changes.email.trim() || null) !== target.email) body.email = changes.email.trim() || null;
    // Send the role only when it changed.
    if (changes.role !== target.role) body.role = changes.role;
    // Send a new password only when one was typed.
    if (changes.password) body.password = changes.password;
    // Save and put the updated account into the list.
    replaceUser(await api.updateUser(target.id, body));
    // Close the dialog and confirm.
    setEditing(null);
    // Show the confirmation message after an update.
    flash('Actor account updated.');
  };

  // The confirmation dialog calls this only after the admin accepts the requested enable or disable action.
  const toggleStatus = async (action: NonNullable<ConfirmAction>) => {
    // Clear any old error.
    setActionError(null);
    // The request may fail, so it is inside a try block.
    try {
      // Change the status and put the updated account into the list.
      replaceUser(await api.setUserStatus(action.userId, action.type));
      // Confirm what was done.
      flash(action.type === 'disable' ? 'Account disabled.' : 'Account enabled.');
    // If an update fails, catch the error and show it.
    } catch (err) {
      // Show why the change was refused.
      setActionError(err instanceof Error ? err.message : 'The account could not be changed.');
    // Whatever happens, stop the saving state.
    } finally {
      // The confirmation is closed either way.
      setConfirmAction(null);
    }
  };

  // Opens the account form with the supervisor role already chosen (used by the missing-supervisor notice).
  const createSupervisor = () => {
    // Pre-select the supervisor role.
    setForm(prev => ({ ...prev, role: 'supervisor' }));
    // Open the create form.
    setShowCreate(true);
    // Show the actor management tab.
    onTabChange('actors');
  };

  // The style of a tab button: highlighted when it is the current tab.
  const tabClass = (button: AdminTab) =>
    // The tab button's style: highlighted when this tab is open.
    `text-sm font-medium px-3 py-1.5 rounded transition-colors ${view === button ? 'bg-slate-100 text-slate-800' : 'text-slate-500 hover:text-slate-700'}`;

  // While the accounts load for the first time, show a message.
  if (users.loading && !users.data) return <LoadingBlock label="Loading accounts…" />;
  // A failure without data shows the error with a retry button.
  if (users.error && !users.data) return <ErrorBlock message={users.error} onRetry={users.reload} />;
  // The accounts, or an empty list.
  const actors = users.data ?? [];

  // How many accounts exist for each role.
  const roleDistribution = Object.fromEntries(ROLES.map(r => [r, actors.filter(u => u.role === r).length])) as Record<Role, number>;
  // Only supervisors upload sensor data, so without an active one AeroGuard cannot receive any engine data.
  const hasActiveSupervisor = actors.some(u => u.role === 'supervisor' && u.status === 'Active');

  // The page: the tab bar, the notices, the tab content, and the edit dialog.
  return (
    // The full-height scrollable column.
    <div className="flex flex-col h-full overflow-auto">
      {/* The tab bar. */}
      <div className="px-6 py-4 border-b border-slate-200 bg-white flex items-center gap-3">
        {/* The overview tab. */}
        <button onClick={() => onTabChange('overview')} className={tabClass('overview')}>System Overview</button>
        {/* The actors tab. */}
        <button onClick={() => onTabChange('actors')} className={tabClass('actors')}>Actor Management</button>
        {/* The alert rules tab. */}
        <button onClick={() => onTabChange('rules')} className={tabClass('rules')}>Alert Rules</button>
      {/* End of the header area. */}
      </div>

      {/* The content area. */}
      <div className="p-6 space-y-6 flex-1">
        {/* The success notice, shown for three seconds. */}
        {notice && (
          // The notice box shown after an action.
          <div className="p-3 rounded border border-green-100 bg-green-50 text-xs text-green-700 flex items-center gap-2">
            {/* The check icon and the notice text. */}
            <CheckCircle2 size={13} /> {notice}
          {/* End of the notice box. */}
          </div>
        )}
        {/* An error from a status change. */}
        {actionError && <InlineError message={actionError} />}
        {/* The warning when no active supervisor exists, with a button to create one. */}
        {!hasActiveSupervisor && (
          // The warning box shown while no supervisor is active.
          <div role="status" className="p-3 rounded border border-amber-200 bg-amber-50 text-xs text-amber-800 flex flex-wrap items-center justify-between gap-3">
            {/* The warning text, with an icon. */}
            <p className="flex items-center gap-2">
              {/* The warning icon. */}
              <AlertTriangle size={14} className="flex-shrink-0 text-amber-600" />
              {/* The warning: no active supervisor account, so no engine data can arrive. */}
              No active {ROLE_LABELS.supervisor} account. Only supervisors can upload sensor-data batches, so AeroGuard
              {/* The rest of the warning sentence. */}
              cannot receive engine data until one exists.
            {/* End of the warning text. */}
            </p>
            {/* The button that opens the form with the supervisor role chosen. */}
            <button onClick={createSupervisor} className="text-xs font-medium px-2.5 py-1 rounded border border-amber-300 bg-white text-amber-800 hover:bg-amber-100">
              {/* The button label. */}
              Create supervisor account
            {/* End of the button. */}
            </button>
          {/* End of the warning box. */}
          </div>
        )}

        {/* The overview tab content. */}
        {view === 'overview' && (
          // The overview section: counts and the role distribution.
          <SystemOverview
            // The total number of accounts.
            totalActors={actors.length}
            // The number of active accounts.
            activeCount={actors.filter(u => u.status === 'Active').length}
            // The number of disabled accounts.
            disabledCount={actors.filter(u => u.status === 'Disabled').length}
            // The number of accounts per role.
            roleDistribution={roleDistribution}
            // The list of accounts.
            actors={actors}
          // End of the overview's attributes.
          />
        )}

        {/* The actor management tab content. */}
        {view === 'actors' && (
          // The actor management section.
          <ActorManagement
            // The list of accounts.
            actors={actors}
            // The signed-in administrator's identifier.
            currentUserId={currentUser.id}
            // Whether the create form is open.
            showCreate={showCreate}
            // Open or close the create form.
            setShowCreate={setShowCreate}
            // The create form's values.
            form={form}
            // Change the create form's values.
            setForm={setForm}
            // The error shown on the create form.
            formError={formError}
            // Whether a save is running.
            saving={saving}
            // Send the create form.
            onCreateSubmit={handleCreate}
            // The pending confirmation for a disable or enable.
            confirmAction={confirmAction}
            // Change the pending confirmation.
            setConfirmAction={setConfirmAction}
            // Disable or enable an account after confirmation.
            onToggleStatus={toggleStatus}
            // Open the edit dialog for an account.
            onEdit={setEditing}
          // End of the actor management attributes.
          />
        )}

        {/* The alert rules tab shows the rules and the alert log together. */}
        {view === 'rules' && (
          // The alert rules and the alert log, shown together.
          <>
            {/* The alert rules section. */}
            <AlertRules />
            {/* The alert log section. */}
            <AlertLog />
          {/* End of the group. */}
          </>
        )}
      {/* End of the page. */}
      </div>

      {/* The edit dialog, shown only when an account is being edited. */}
      {editing && <EditActorModal actor={editing} onClose={() => setEditing(null)} onSave={handleEdit} />}
    {/* End of the component. */}
    </div>
  );
}

// The overview tab: the status card, the totals, the role distribution, and the most recent account activity.
function SystemOverview({
  // The props of the overview: the counts, the distribution and the accounts.
  totalActors, activeCount, disabledCount, roleDistribution, actors,
// The prop types begin.
}: {
  // The total number of accounts.
  totalActors: number;
  // The number of active accounts.
  activeCount: number;
  // The number of disabled accounts.
  disabledCount: number;
  // The number of accounts per role.
  roleDistribution: Record<Role, number>;
  // The list of accounts.
  actors: User[];
// The prop types end.
}) {
  // Summary totals and role distribution are calculated from the same list that ActorManagement edits.
  return (
    // The stacked sections of the overview.
    <div className="space-y-5">
      {/* The platform status card. */}
      <SystemStatusCard />
      {/* The four totals. */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {/* The four summary cards. */}
        {[
          // The card for all registered accounts.
          { label: 'Registered Actors', value: totalActors, sub: 'Total accounts' },
          // The card for active accounts, in green.
          { label: 'Active Accounts', value: activeCount, sub: 'Currently active', color: '#16a34a' },
          // The card for disabled accounts, in red.
          { label: 'Disabled Accounts', value: disabledCount, sub: 'Access suspended', color: '#dc2626' },
          // The card for the number of roles.
          { label: 'Roles', value: ROLES.length, sub: 'Engineer · Supervisor · Admin' },
        // Build one card for each entry.
        ].map(m => (
          // One total card.
          <div key={m.label} className="bg-white border border-slate-200 rounded-lg p-4">
            {/* The card's label. */}
            <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">{m.label}</p>
            {/* The card's value, coloured when given. */}
            <p className="font-mono text-2xl font-bold mt-2" style={{ color: m.color ?? '#1e293b' }}>{m.value}</p>
            {/* The card's note. */}
            <p className="text-[10px] text-slate-400 mt-1">{m.sub}</p>
          {/* End of the card. */}
          </div>
        ))}
      {/* End of the summary row. */}
      </div>

      {/* The bar chart of accounts per role. */}
      <div className="bg-white border border-slate-200 rounded-lg p-4">
        {/* The heading of the role distribution. */}
        <p className="text-xs font-semibold text-slate-700 uppercase tracking-wide mb-3">Role Distribution</p>
        {/* The list of role bars. */}
        <div className="space-y-2">
          {/* One bar per role, as wide as its share of the accounts. */}
          {ROLES.map(r => (
            // One bar for each role.
            <div key={r} className="flex items-center gap-3">
              {/* The role's name. */}
              <p className="text-xs text-slate-600 w-44">{ROLE_LABELS[r]}</p>
              {/* The bar track. */}
              <div className="flex-1 h-2 rounded-full bg-slate-100 overflow-hidden">
                {/* The bar's width: the share of accounts with this role. */}
                <div className="h-full rounded-full bg-blue-500" style={{ width: `${(roleDistribution[r] / Math.max(1, totalActors)) * 100}%` }} />
              {/* End of the bar track. */}
              </div>
              {/* The number of accounts with this role. */}
              <span className="font-mono text-xs text-slate-700 w-6 text-right">{roleDistribution[r]}</span>
            {/* End of the role row. */}
            </div>
          ))}
        {/* End of the role list. */}
        </div>
      {/* End of the distribution card. */}
      </div>

      {/* The five accounts that signed in most recently. */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        {/* The table header of recent account activity. */}
        <div className="px-4 py-3 border-b border-slate-100">
          {/* The heading text. */}
          <p className="text-xs font-semibold text-slate-700 uppercase tracking-wide">Recent Account Activity</p>
        {/* End of the table header. */}
        </div>
        {/* The table of accounts. */}
        <table className="w-full text-sm">
          {/* The table header. */}
          <thead>
            {/* The header row. */}
            <tr className="border-b border-slate-200 bg-slate-50">
              {/* One heading per column. */}
              {['Actor', 'Role', 'Status', 'Last Access'].map(h => (
                // One column heading per name.
                <th key={h} className="text-left px-4 py-2.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">{h}</th>
              ))}
            {/* End of the header row. */}
            </tr>
          {/* End of the table header. */}
          </thead>
          {/* The table body. */}
          <tbody className="divide-y divide-slate-100">
            {/* Sort a copy by last access (newest first), then take the first five. */}
            {[...actors].sort((a, b) => (b.lastAccess ?? '').localeCompare(a.lastAccess ?? '')).slice(0, 5).map(u => (
              // One row per account.
              <tr key={u.id} className="hover:bg-slate-50">
                {/* The name and the username. */}
                <td className="px-4 py-3">
                  {/* The account's full name. */}
                  <p className="text-sm font-medium text-slate-800">{u.name}</p>
                  {/* The account's username. */}
                  <p className="text-xs font-mono text-slate-400">{u.username}</p>
                {/* End of the account cell. */}
                </td>
                {/* The readable role. */}
                <td className="px-4 py-3 text-xs text-slate-600">{ROLE_LABELS[u.role]}</td>
                {/* The status, in green or red with its icon. */}
                <td className="px-4 py-3">
                  {/* The status badge: green when active, red when disabled. */}
                  <span className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded ${u.status === 'Active' ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'}`}>
                    {/* The status icon. */}
                    {u.status === 'Active' ? <UserCheck size={11} /> : <UserX size={11} />}
                    {/* The status text. */}
                    {u.status}
                  {/* End of the status badge. */}
                  </span>
                {/* End of the status cell. */}
                </td>
                {/* The last sign-in, or "Never". */}
                <td className="px-4 py-3 text-xs font-mono text-slate-500">{formatTimestamp(u.lastAccess, 'Never')}</td>
              {/* End of the account row. */}
              </tr>
            ))}
          {/* End of the table body. */}
          </tbody>
        {/* End of the table. */}
        </table>
      {/* End of the table box. */}
      </div>
    {/* End of the component. */}
    </div>
  );
}

// The actor management tab: the create form, the confirmation dialog, and the table of accounts.
function ActorManagement({
  // The props of the actor management section.
  actors, currentUserId, showCreate, setShowCreate, form, setForm, formError, saving, onCreateSubmit,
  // The props continue.
  confirmAction, setConfirmAction, onToggleStatus, onEdit,
// The prop types begin.
}: {
  // The list of accounts.
  actors: User[];
  // The signed-in administrator's identifier.
  currentUserId: string;
  // Whether the create form is open.
  showCreate: boolean;
  // Open or close the create form.
  setShowCreate: (v: boolean) => void;
  // The create form's values.
  form: CreateForm;
  // Change the create form's values.
  setForm: (f: CreateForm | ((prev: CreateForm) => CreateForm)) => void;
  // The error shown on the create form.
  formError: string;
  // Whether a save is running.
  saving: boolean;
  // Send the create form.
  onCreateSubmit: (e: React.FormEvent) => void;
  // The pending confirmation.
  confirmAction: ConfirmAction;
  // Change the pending confirmation.
  setConfirmAction: (a: ConfirmAction) => void;
  // Disable or enable an account after confirmation.
  onToggleStatus: (action: NonNullable<ConfirmAction>) => void;
  // Open the edit dialog.
  onEdit: (user: User) => void;
// The prop types end.
}) {
  // The start of the ids that link each label of the create form to its field.
  const fieldId = useId();
  // The title of the confirmation dialog, also its name for screen readers.
  const confirmTitle = confirmAction?.type === 'disable' ? 'Disable Account' : 'Enable Account';
  // This child receives callbacks rather than changing the account list itself, keeping AdminDashboard as the state owner.
  return (
    // The stacked parts of the tab.
    <div className="space-y-4">
      {/* The heading with the count and the create button. */}
      <div className="flex items-center justify-between">
        {/* The title block. */}
        <div>
          {/* The section heading. */}
          <h2 className="text-sm font-semibold text-slate-800">Actor Management</h2>
          {/* The number of accounts. */}
          <p className="text-xs text-slate-500 mt-0.5">{countLabel(actors.length, 'account')} registered</p>
        {/* End of the title block. */}
        </div>
        {/* Opens the create form. */}
        <button
          // The button that opens the create form.
          onClick={() => setShowCreate(true)}
          // The button's layout and text style.
          className="flex items-center gap-1.5 text-sm font-medium text-white px-3 py-1.5 rounded transition-colors"
          // The button's blue colour.
          style={{ backgroundColor: '#1d4ed8' }}
        // End of the button's attributes.
        >
          {/* The button label with a plus icon. */}
          <Plus size={14} /> Create Actor
        {/* End of the button. */}
        </button>
      {/* End of the title row. */}
      </div>

      {/* The create form, shown only when opened. */}
      {showCreate && (
        // The create form card.
        <div className="bg-white border border-slate-200 rounded-lg p-5 shadow-sm">
          {/* The form heading and close button. */}
          <div className="flex items-center justify-between mb-4">
            {/* The form's heading. */}
            <h3 className="text-xs font-semibold text-slate-700 uppercase tracking-wide">New Actor Account</h3>
            {/* The close button for the form. */}
            <button onClick={() => setShowCreate(false)} className="text-slate-400 hover:text-slate-600" aria-label="Close the new account form"><X size={16} /></button>
          {/* End of the form heading. */}
          </div>
          {/* The form error, when there is one. */}
          {formError && (
            // The error box shown on the form.
            <div className="p-3 rounded mb-3 text-xs text-red-700 bg-red-50 border border-red-200">{formError}</div>
          )}
          {/* The form fields; submitting calls onCreateSubmit. */}
          <form onSubmit={onCreateSubmit} className="grid grid-cols-2 gap-3">
            {/* The full-name field. */}
            <div className="col-span-2 sm:col-span-1 space-y-1">
              {/* The full name label. */}
              <label htmlFor={`${fieldId}-name`} className="text-xs font-medium text-slate-600">Full Name</label>
              {/* The full name field: its value, its update, its hint and that it is required. */}
              <input id={`${fieldId}-name`} value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} placeholder="Full name" required
                // The field's style, including the focus ring.
                className="w-full border border-slate-200 rounded px-3 py-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 placeholder-slate-400" />
            {/* End of the full name field. */}
            </div>
            {/* The username field. */}
            <div className="col-span-2 sm:col-span-1 space-y-1">
              {/* The username label. */}
              <label htmlFor={`${fieldId}-username`} className="text-xs font-medium text-slate-600">Username</label>
              {/* The username field: its value, its update, its hint and that it is required. */}
              <input id={`${fieldId}-username`} value={form.username} onChange={e => setForm(p => ({ ...p, username: e.target.value }))} placeholder="username" required
                // The field's style, in monospace.
                className="w-full border border-slate-200 rounded px-3 py-2 text-sm font-mono text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 placeholder-slate-400" />
            {/* End of the username field. */}
            </div>
            {/* The optional e-mail field. */}
            <div className="col-span-2 sm:col-span-1 space-y-1">
              {/* The e-mail label. */}
              <label htmlFor={`${fieldId}-email`} className="text-xs font-medium text-slate-600">E-mail (for alert e-mails, optional)</label>
              {/* The e-mail field: its value, its update and its hint. */}
              <input id={`${fieldId}-email`} type="email" value={form.email} onChange={e => setForm(p => ({ ...p, email: e.target.value }))} placeholder="name@airline.com"
                // The field's style.
                className="w-full border border-slate-200 rounded px-3 py-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 placeholder-slate-400" />
            {/* End of the e-mail field. */}
            </div>
            {/* The temporary password field. */}
            <div className="col-span-2 sm:col-span-1 space-y-1">
              {/* The temporary password label. */}
              <label htmlFor={`${fieldId}-password`} className="text-xs font-medium text-slate-600">Temporary Password</label>
              {/* The password field: its value, its update, its hint and that it is required. */}
              <input id={`${fieldId}-password`} type="password" value={form.password} onChange={e => setForm(p => ({ ...p, password: e.target.value }))} placeholder="Temporary password" required
                // The field's style.
                className="w-full border border-slate-200 rounded px-3 py-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 placeholder-slate-400" />
            {/* End of the password field. */}
            </div>
            {/* The role picker. */}
            <RoleField className="col-span-2 sm:col-span-1" value={form.role} onChange={role => setForm(p => ({ ...p, role }))} />
            {/* The account status. */}
            <div className="col-span-2 sm:col-span-1 space-y-1">
              {/* The account status label. */}
              <label htmlFor={`${fieldId}-status`} className="text-xs font-medium text-slate-600">Account Status</label>
              {/* The status selector: its value and its update. */}
              <select id={`${fieldId}-status`} value={form.status} onChange={e => setForm(p => ({ ...p, status: e.target.value as 'Active' | 'Disabled' }))}
                // The selector's style.
                className="w-full border border-slate-200 rounded px-3 py-2 text-sm text-slate-800 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500">
                {/* The Active option. */}
                <option value="Active">Active</option>
                {/* The Disabled option. */}
                <option value="Disabled">Disabled</option>
              {/* End of the status selector. */}
              </select>
            {/* End of the status field. */}
            </div>
            {/* The cancel and create buttons. */}
            <div className="col-span-2 flex items-center justify-end gap-2">
              {/* The cancel and save buttons. */}
              <button type="button" onClick={() => setShowCreate(false)} className="px-3 py-1.5 text-sm border border-slate-200 text-slate-600 rounded hover:bg-slate-50">Cancel</button>
              {/* The save button, which shows a saving label while running. */}
              <button type="submit" disabled={saving} className="px-4 py-1.5 text-sm font-medium text-white rounded disabled:opacity-70" style={{ backgroundColor: '#1d4ed8' }}>{saving ? 'Creating…' : 'Create Account'}</button>
            {/* End of the button row. */}
            </div>
          {/* End of the form. */}
          </form>
        {/* End of the create form card. */}
        </div>
      )}

      {/* The confirmation dialog for disabling or enabling an account. */}
      {confirmAction && (
        // The confirmation dialog over the dimmed page; Escape or a click beside it cancels.
        <Modal label={confirmTitle} onClose={() => setConfirmAction(null)} layer="flex items-center justify-center"
               // The backdrop's colour, and the box's look.
               backdrop="absolute inset-0 bg-black/20" panel="relative bg-white rounded-lg border border-slate-200 shadow-xl p-5 w-80">
          {/* The dialog title. */}
          <h3 className="text-sm font-semibold text-slate-800 mb-2">{confirmTitle}</h3>
          {/* What the action means. */}
          <p className="text-xs text-slate-600 mb-4">
            {/* The explanation of the action. */}
            {confirmAction.type === 'disable'
              // The explanation when disabling.
              ? 'This will prevent the actor from accessing AeroGuard. You can re-enable the account at any time.'
              // The explanation when enabling.
              : 'This will restore access for the actor.'}
          {/* End of the explanation. */}
          </p>
          {/* The cancel and confirm buttons. */}
          <div className="flex gap-2 justify-end">
            {/* The button row of the dialog. */}
            <button onClick={() => setConfirmAction(null)} className="px-3 py-1.5 text-sm border border-slate-200 text-slate-600 rounded hover:bg-slate-50">Cancel</button>
            {/* The confirm button. */}
            <button
              // Perform the confirmed action when clicked.
              onClick={() => onToggleStatus(confirmAction)}
              // The confirm button's colour: red for disable, green for enable.
              className={`px-3 py-1.5 text-sm font-medium text-white rounded ${confirmAction.type === 'disable' ? 'bg-red-600 hover:bg-red-700' : 'bg-green-600 hover:bg-green-700'}`}
            // End of the confirm button's attributes.
            >
              {/* The confirm button's label. */}
              {confirmAction.type === 'disable' ? 'Disable' : 'Enable'}
            {/* End of the confirm button. */}
            </button>
          {/* End of the button row. */}
          </div>
        {/* End of the dialog. */}
        </Modal>
      )}

      {/* The table of accounts. */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        {/* The table of accounts. */}
        <table className="w-full text-sm">
          {/* The table header. */}
          <thead>
            {/* The header row. */}
            <tr className="border-b border-slate-200 bg-slate-50">
              {/* One heading per column. */}
              {['Actor', 'Username', 'Role', 'Status', 'Last Access', 'Actions'].map(h => (
                // One column heading per name.
                <th key={h} className="text-left px-4 py-2.5 text-xs font-semibold text-slate-500 uppercase tracking-wide">{h}</th>
              ))}
            {/* End of the header row. */}
            </tr>
          {/* End of the table header. */}
          </thead>
          {/* The table body. */}
          <tbody className="divide-y divide-slate-100">
            {/* One row per account. */}
            {actors.map(u => (
              // One row for each account.
              <tr key={u.id} className="hover:bg-slate-50">
                {/* The full name. */}
                <td className="px-4 py-3 font-medium text-slate-800 text-sm">{u.name}</td>
                {/* The username. */}
                <td className="px-4 py-3 font-mono text-xs text-slate-600">{u.username}</td>
                {/* The readable role. */}
                <td className="px-4 py-3 text-xs text-slate-600">{ROLE_LABELS[u.role]}</td>
                {/* The status badge. */}
                <td className="px-4 py-3">
                  {/* The status badge for the account. */}
                  <span className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded ${u.status === 'Active' ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'}`}>
                    {/* The status icon. */}
                    {u.status === 'Active' ? <UserCheck size={11} /> : <UserX size={11} />}
                    {/* The status text. */}
                    {u.status}
                  {/* End of the status badge. */}
                  </span>
                {/* End of the status cell. */}
                </td>
                {/* The last sign-in, or "Never". */}
                <td className="px-4 py-3 text-xs font-mono text-slate-500">{formatTimestamp(u.lastAccess, 'Never')}</td>
                {/* The edit button and, for other accounts, the enable or disable button. */}
                <td className="px-4 py-3">
                  {/* The action buttons for the account. */}
                  <div className="flex items-center gap-2">
                    {/* Opens the edit dialog for this account. */}
                    <button
                      // Open the edit dialog for this account.
                      onClick={() => onEdit(u)}
                      // The button's style.
                      className="flex items-center gap-1 text-xs font-medium px-2 py-1 rounded border border-slate-200 text-slate-600 hover:bg-slate-50 transition-colors"
                    // End of the button's attributes.
                    >
                      {/* The pencil icon and the label. */}
                      <Pencil size={11} /> Edit
                    {/* End of the edit button. */}
                    </button>
                    {/* An administrator cannot disable or enable their own account here. */}
                    {u.id !== currentUserId && <button
                      // Disable or enable this account, after confirmation.
                      onClick={() => setConfirmAction({ type: u.status === 'Active' ? 'disable' : 'enable', userId: u.id })}
                      // The button's style: red when it will disable, green when it will enable.
                      className={`text-xs font-medium px-2 py-1 rounded border transition-colors ${
                        // Red for an active account.
                        u.status === 'Active'
                          // The red style.
                          ? 'border-red-200 text-red-600 hover:bg-red-50'
                          // Green for a disabled account.
                          : 'border-green-200 text-green-600 hover:bg-green-50'
                      }`}
                    // End of the button's attributes.
                    >
                      {/* The button label. */}
                      {u.status === 'Active' ? 'Disable' : 'Enable'}
                    {/* End of the button. */}
                    </button>}
                  {/* End of the action area. */}
                  </div>
                {/* End of the action cell. */}
                </td>
              {/* End of the account row. */}
              </tr>
            ))}
          {/* End of the table body. */}
          </tbody>
        {/* End of the table. */}
        </table>
      {/* End of the table box. */}
      </div>
    {/* End of the component. */}
    </div>
  );
}

/** The role picker of both account forms: a required, explicit choice that says what the chosen role may do. */
function RoleField({ value, onChange, className = '' }: { value: Role | ''; onChange: (role: Role) => void; className?: string }) {
  // A unique id, so the label and the select are linked.
  const id = useId();
  // The role selector is shown.
  return (
    // The field wrapper, with the optional extra class names.
    <div className={`space-y-1 ${className}`}>
      {/* The label linked to the select. */}
      <label htmlFor={id} className="text-xs font-medium text-slate-600">Actor Role</label>
      {/* The role drop-down; an unchosen placeholder comes first. */}
      <select id={id} required value={value} onChange={e => onChange(e.target.value as Role)}
        // The selector's style.
        className="w-full border border-slate-200 rounded px-3 py-2 text-sm text-slate-800 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500">
        {/* The first option: a placeholder that cannot be chosen. */}
        <option value="" disabled>Choose a role…</option>
        {/* One option for each role. */}
        {ROLES.map(r => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
      {/* End of the selector. */}
      </select>
      {/* What the chosen role may do. */}
      {value && <p className="text-[11px] text-slate-500 leading-snug">{ROLE_DUTIES[value]}</p>}
    {/* End of the field. */}
    </div>
  );
}

// The dialog for editing an account: name, e-mail, role and an optional password reset.
function EditActorModal({ actor, onClose, onSave }: { actor: User; onClose: () => void; onSave: (actor: User, changes: EditForm) => Promise<void> }) {
  // The edit values, starting from the account's current values.
  const [form, setForm] = useState<EditForm>({ name: actor.name, email: actor.email ?? '', role: actor.role, password: '' });
  // The message of a failed save, or an empty text.
  const [error, setError] = useState('');
  // True while the save is running.
  const [saving, setSaving] = useState(false);
  // The start of the ids that link each label of the dialog to its field.
  const fieldId = useId();

  // Save the form; a failure is shown inside the dialog.
  const submit = async (e: React.FormEvent) => {
    // Stop the browser from reloading the page.
    e.preventDefault();
    // Show the saving state and clear the old error.
    setSaving(true);
    // Clear any earlier error.
    setError('');
    // The save may fail, so it is inside a try block.
    try {
      // Hand the changes to the page, which sends them to the server.
      await onSave(actor, form);
    // If saving fails, catch the error and show it.
    } catch (err) {
      // Show why the save failed, and stop the saving state.
      setError(err instanceof Error ? err.message : 'The account could not be updated.');
      // Whatever happens, stop the saving state.
      setSaving(false);
    }
  };

  // The style shared by the inputs of this dialog.
  const input = 'w-full border border-slate-200 rounded px-3 py-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 placeholder-slate-400';
  // The dialog: a form in a centred card over a dark backdrop.
  return (
    // The dialog, named after the account. Escape closes it; a click beside it does not, so typed changes are not lost.
    <Modal label={`Edit Actor ${actor.username}`} onClose={onClose} closeOnBackdrop={false} layer="flex items-center justify-center"
           // The backdrop's colour, and the card's look.
           backdrop="absolute inset-0 bg-black/20" panel="relative bg-white rounded-lg border border-slate-200 shadow-xl p-5 w-96">
      {/* The form. */}
      <form onSubmit={submit} className="space-y-3">
        {/* The title with the username, and the close button. */}
        <div className="flex items-center justify-between">
          {/* The dialog heading with the account's username. */}
          <h3 className="text-sm font-semibold text-slate-800">Edit Actor <span className="font-mono text-slate-500">{actor.username}</span></h3>
          {/* The close button. */}
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-600" aria-label="Close"><X size={16} /></button>
        {/* End of the dialog heading. */}
        </div>
        {/* The save error, when there is one. */}
        {error && <InlineError message={error} />}
        {/* The full-name field. */}
        <div className="space-y-1">
          {/* The full name label. */}
          <label htmlFor={`${fieldId}-name`} className="text-xs font-medium text-slate-600">Full Name</label>
          {/* The full name field, required. */}
          <input id={`${fieldId}-name`} value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} required className={input} />
        {/* End of the full name field. */}
        </div>
        {/* The e-mail field. */}
        <div className="space-y-1">
          {/* The e-mail label. */}
          <label htmlFor={`${fieldId}-email`} className="text-xs font-medium text-slate-600">E-mail</label>
          {/* The e-mail field. */}
          <input id={`${fieldId}-email`} type="email" value={form.email} onChange={e => setForm(p => ({ ...p, email: e.target.value }))} className={input} />
        {/* End of the e-mail field. */}
        </div>
        {/* The role picker. */}
        <RoleField value={form.role} onChange={role => setForm(p => ({ ...p, role }))} />
        {/* A warning when the role changes, because the person is signed out. */}
        {form.role !== actor.role && (
          // The warning that saving signs the person out.
          <p className="text-[11px] text-amber-700">
            {/* The warning text: they sign in again to get the new role's pages. */}
            Saving signs {actor.name} out of AeroGuard; they sign in again to get the {ROLE_LABELS[form.role]} pages.
          {/* End of the warning. */}
          </p>
        )}
        {/* The optional password reset. */}
        <div className="space-y-1">
          {/* The password label. */}
          <label htmlFor={`${fieldId}-password`} className="text-xs font-medium text-slate-600">Reset Password (leave empty to keep)</label>
          {/* The password field: leave empty to keep the old password. */}
          <input id={`${fieldId}-password`} type="password" value={form.password} onChange={e => setForm(p => ({ ...p, password: e.target.value }))} autoComplete="new-password" className={input} />
        {/* End of the password field. */}
        </div>
        {/* The cancel and save buttons. */}
        <div className="flex justify-end gap-2 pt-1">
          {/* The cancel and save buttons. */}
          <button type="button" onClick={onClose} className="px-3 py-1.5 text-sm border border-slate-200 text-slate-600 rounded hover:bg-slate-50">Cancel</button>
          {/* The save button, which shows a saving label while running. */}
          <button type="submit" disabled={saving} className="px-4 py-1.5 text-sm font-medium text-white rounded disabled:opacity-70" style={{ backgroundColor: '#1d4ed8' }}>{saving ? 'Saving…' : 'Save Changes'}</button>
        {/* End of the button row. */}
        </div>
      {/* End of the form. */}
      </form>
    {/* End of the edit dialog. */}
    </Modal>
  );
}

// The plain-language description of each rule type.
const RULE_DESCRIPTIONS: Record<AlertRule['ruleType'], string> = {
  // The Health Score falls below a threshold.
  health_below: 'Health Score falls below the threshold',
  // The remaining life falls below a threshold.
  rul_below: 'Estimated RUL falls below the threshold (cycles)',
  // The risk reaches a minimum level.
  risk_at_least: 'Risk classification reaches the minimum level',
  // The anomaly check flags the engine.
  anomaly_detected: 'The anomaly check flags the engine',
};

// The alert rules editor: enable a rule, change its threshold or minimum risk, and choose its recipients.
function AlertRules() {
  // The rules, loaded once.
  const rules = useAsync(api.alertRules);
  // The message of a failed save, or null.
  const [error, setError] = useState<string | null>(null);
  // The id of the rule being saved, or null.
  const [busy, setBusy] = useState<string | null>(null);
  // The start of the ids that link each rule's "Minimum risk" label to its selector.
  const fieldId = useId();

  // Save changes to one rule and put the updated rule into the list.
  const save = async (rule: AlertRule, changes: Parameters<typeof api.updateRule>[1]) => {
    // Mark the rule as busy and clear the old error.
    setBusy(rule.id);
    // Clear any earlier error.
    setError(null);
    // The save may fail, so it is inside a try block.
    try {
      // Send the changes and take the updated rule.
      const updated = await api.updateRule(rule.id, changes);
      // Replace the rule in the list.
      rules.setData(prev => (prev ?? []).map(r => (r.id === updated.id ? updated : r)));
    // If the save fails, catch the error and show it.
    } catch (err) {
      // Show why the rule could not be saved.
      setError(err instanceof Error ? err.message : 'The rule could not be saved.');
    // Whatever happens, stop the busy marker.
    } finally {
      // The rule is no longer busy.
      setBusy(null);
    }
  };

  // Add or remove a recipient role from a rule, then save the new list.
  const toggleRole = (rule: AlertRule, role: Role) => {
    // Remove the role when it is there; otherwise add it.
    const next = rule.recipientRoles.includes(role) ? rule.recipientRoles.filter(r => r !== role) : [...rule.recipientRoles, role];
    // Save the new list of roles.
    void save(rule, { recipientRoles: next });
  };

  // While the rules load for the first time, show a message.
  if (rules.loading && !rules.data) return <LoadingBlock label="Loading alert rules…" />;
  // A failure without data shows the error with a retry button.
  if (rules.error && !rules.data) return <ErrorBlock message={rules.error} onRetry={rules.reload} />;

  // The page: a heading, the error, and one card per rule.
  return (
    // The column, limited in width.
    <div className="space-y-4 max-w-3xl">
      {/* The heading. */}
      <div>
        {/* The rules section heading. */}
        <h2 className="text-sm font-semibold text-slate-800">Alert Rules</h2>
        {/* The explanation: alerts are created after each analysis. */}
        <p className="text-xs text-slate-500 mt-0.5">Alerts are created automatically after every analysis. Recipients are chosen by role.</p>
      {/* End of the heading block. */}
      </div>
      {/* The save error, when there is one. */}
      {error && <InlineError message={error} />}
      {/* One card per rule. */}
      {(rules.data ?? []).map(rule => (
        // One card for each alert rule.
        <div key={rule.id} className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
          {/* The rule name, its description and severity, and the enabled checkbox. */}
          <div className="flex items-start justify-between gap-3">
            {/* The rule's name and description. */}
            <div>
              {/* The rule's name. */}
              <p className="text-sm font-semibold text-slate-800">{rule.name}</p>
              {/* The rule's description and severity. */}
              <p className="text-xs text-slate-500 mt-0.5">{RULE_DESCRIPTIONS[rule.ruleType]} · severity {rule.severity}</p>
            {/* End of the description. */}
            </div>
            {/* Switches the rule on or off. */}
            <label className="flex items-center gap-2 text-xs text-slate-600">
              {/* The enabled checkbox: saves the change when toggled. */}
              <input type="checkbox" checked={rule.enabled} disabled={busy === rule.id} onChange={e => void save(rule, { enabled: e.target.checked })} />
              {/* The label for the checkbox. */}
              Enabled
            {/* End of the checkbox label. */}
            </label>
          {/* End of the enabled row. */}
          </div>
          {/* The threshold, minimum risk and recipient settings. */}
          <div className="flex flex-wrap items-center gap-6">
            {/* The threshold editor, only for rules that have one. */}
            {rule.threshold !== null && (
              // The threshold field, for rules that need a number.
              <ThresholdField rule={rule} disabled={busy === rule.id} onSave={value => save(rule, { threshold: value })} />
            )}
            {/* The minimum-risk drop-down, only for risk rules. */}
            {rule.minRisk && (
              // The minimum risk selector.
              <div className="space-y-1">
                {/* The minimum risk label. */}
                <label htmlFor={`${fieldId}-${rule.id}-min-risk`} className="text-xs font-medium text-slate-600">Minimum risk</label>
                {/* The minimum risk selector: saves the change when chosen. */}
                <select id={`${fieldId}-${rule.id}-min-risk`} value={rule.minRisk} disabled={busy === rule.id} onChange={e => void save(rule, { minRisk: e.target.value })}
                  // The selector's style.
                  className="block border border-slate-200 rounded px-2 py-1 text-sm bg-white">
                  {/* One option for each risk level. */}
                  {['Low', 'Medium', 'High', 'Critical'].map(r => <option key={r}>{r}</option>)}
                {/* End of the selector. */}
                </select>
              {/* End of the minimum risk field. */}
              </div>
            )}
            {/* The recipient roles as checkboxes; the last remaining role cannot be unticked. */}
            <div className="space-y-1">
              {/* The recipients label. */}
              <p className="text-xs font-medium text-slate-600">Recipients</p>
              {/* The row of recipient checkboxes. */}
              <div className="flex gap-3">
                {/* One checkbox for each role. */}
                {ROLES.map(role => (
                  // The checkbox label row.
                  <label key={role} className="flex items-center gap-1.5 text-xs text-slate-600">
                    {/* The checkbox: whether this role receives the alert. */}
                    <input type="checkbox" checked={rule.recipientRoles.includes(role)}
                      // Disable the checkbox while busy, and when it is the only recipient.
                      disabled={busy === rule.id || (rule.recipientRoles.length === 1 && rule.recipientRoles[0] === role)}
                      // Toggle the role when changed.
                      onChange={() => toggleRole(rule, role)} />
                    {/* The role's name. */}
                    {ROLE_LABELS[role]}
                  {/* End of the checkbox label. */}
                  </label>
                ))}
              {/* End of the recipients row. */}
              </div>
            {/* End of the rule's body. */}
            </div>
          {/* End of the rule card's body. */}
          </div>
        {/* End of the rule card. */}
        </div>
      ))}
    {/* End of the list. */}
    </div>
  );
}

// The number box for a rule's threshold, with a Save button that is enabled only when the value has changed.
function ThresholdField({ rule, disabled, onSave }: { rule: AlertRule; disabled: boolean; onSave: (value: number) => Promise<void> }) {
  // The text in the box, starting from the current threshold.
  const [value, setValue] = useState(String(rule.threshold));
  // True when the typed number differs from the saved one.
  const changed = Number(value) !== rule.threshold;
  // The id that links the label to the number box.
  const fieldId = useId();
  // The label, the number box, and the Save button.
  return (
    // The threshold field's block.
    <div className="space-y-1">
      {/* The threshold label. */}
      <label htmlFor={fieldId} className="text-xs font-medium text-slate-600">Threshold</label>
      {/* The threshold row: the input and its save button. */}
      <div className="flex items-center gap-2">
        {/* The number input: whole numbers from 1 (the server refuses a value beyond the rule's range and names it). */}
        <input id={fieldId} type="number" min={1} step={1} value={value} onChange={e => setValue(e.target.value)}
          // The number input's style.
          className="w-24 border border-slate-200 rounded px-2 py-1 text-sm font-mono" />
        {/* Saves the typed number; disabled while busy, unchanged, or empty. */}
        <button disabled={disabled || !changed || value === ''} onClick={() => void onSave(Number(value))}
          // The save button.
          className="text-xs font-medium px-2 py-1 rounded border border-slate-200 text-slate-700 hover:bg-slate-50 disabled:opacity-40">Save</button>
      {/* End of the threshold row. */}
      </div>
    {/* End of the threshold field. */}
    </div>
  );
}
