// Frontend test: the administrator account pages with a mocked api (creating, changing and warning about accounts).
// Run with npm test from the frontend folder; render draws the page in a fake browser and screen finds what a user sees.

// The test framework: describe groups tests, it is one test, expect checks a result, beforeEach runs before each test, vi replaces modules and functions with fakes.
import { beforeEach, describe, expect, it, vi } from 'vitest';
// The rendering helpers: fireEvent simulates clicks and typing, waitFor waits for a condition.
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
// State, for the helper that keeps the open tab as App does.
import { useState } from 'react';
// The dashboard under test.
import AdminDashboard from './AdminDashboard';
// The type of the dashboard's tabs.
import type { AdminTab } from './AdminDashboard';
// The real API module, which the tests replace with fakes below.
import { api } from '../../api/endpoints';
// The role and user types, used for typing the helper below.
import type { Role, User } from '../../types';

// Replace the real API module with fakes: each endpoint the dashboard can call becomes a vi.fn().
vi.mock('../../api/endpoints', () => ({
  // The fake account functions the dashboard can call.
  api: { users: vi.fn(), createUser: vi.fn(), updateUser: vi.fn(), setUserStatus: vi.fn(), systemStatus: vi.fn() },
}));
// The typed view of the fake API, so each fake can be given its expected answer.
const mocked = vi.mocked(api);
// Builds a sample account with the given username, role and status.
function account(username: string, role: Role, status: User['status'] = 'Active'): User {
  // Return the account record.
  return { id: username, name: `${username} name`, username, email: null, role, status, lastAccess: null, createdAt: '2026-11-27T12:00:00+00:00' };
}
// The signed-in administrator.
const admin = account('admin', 'admin');
// The warning shown when no active supervisor exists.
const noSupervisorNotice = /No active Maintenance Supervisor account/;

// Draws the dashboard as App does: App keeps the open tab (it is also the menu item), so this helper keeps it too.
function Dashboard({ start }: { start: AdminTab }) {
  // The open tab, starting where the test asks.
  const [tab, setTab] = useState<AdminTab>(start);
  // The dashboard with the kept tab and the signed-in administrator.
  return <AdminDashboard tab={tab} onTabChange={setTab} currentUser={admin} />;
}

// Draws the dashboard on the given tab with the administrator signed in.
function renderDashboard(start: AdminTab = 'actors') {
  // Draw it.
  render(<Dashboard start={start} />);
}

// Before each test: clear every fake, then keep the platform status card pending forever, since it is not under test.
beforeEach(() => {
  // Clear all fakes so one test cannot leak answers into the next.
  vi.resetAllMocks();
  // The platform status card never resolves in these tests.
  mocked.systemStatus.mockReturnValue(new Promise(() => {})); // the platform status card is not under test
});

// The group of tests for account management.
describe('AdminDashboard accounts', () => {
  // A new account needs a role chosen explicitly, and the chosen role's rights are explained.
  it('requires an explicit role for a new account and says what the role may do', async () => {
    // The only existing account is the administrator.
    mocked.users.mockResolvedValue([admin]);
    // Creating an account returns a new account with the submitted username and role.
    mocked.createUser.mockImplementation(async body => account(body.username, body.role));
    // Draw the dashboard on the accounts view.
    renderDashboard();
    // Open the create-actor form.
    fireEvent.click(await screen.findByRole('button', { name: /Create Actor/ }));
    // Fill in the full name; each field is found by its label, as a screen reader finds it.
    fireEvent.change(screen.getByLabelText('Full Name'), { target: { value: 'Sam Supervisor' } });
    // Fill in the username.
    fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'sam' } });
    // Fill in a temporary password.
    fireEvent.change(screen.getByLabelText('Temporary Password'), { target: { value: 'long-enough' } });
    // Find the role selector.
    const role = screen.getByLabelText('Actor Role') as HTMLSelectElement;
    // No role is preselected.
    expect(role.value).toBe('');

    // Try to create the account without a role.
    fireEvent.click(screen.getByRole('button', { name: 'Create Account' }));
    // Nothing was sent.
    expect(mocked.createUser).not.toHaveBeenCalled();

    // Choose the supervisor role.
    fireEvent.change(role, { target: { value: 'supervisor' } });
    // The explanation of the supervisor rights appears.
    expect(screen.getByText(/Uploads sensor-data batches/)).toBeTruthy();
    // Create the account.
    fireEvent.click(screen.getByRole('button', { name: 'Create Account' }));
    // The request carries the username and the supervisor role.
    await waitFor(() => expect(mocked.createUser).toHaveBeenCalledWith(expect.objectContaining({ username: 'sam', role: 'supervisor' })));
    // The no-supervisor warning disappears.
    await waitFor(() => expect(screen.queryByText(noSupervisorNotice)).toBeNull());
  });

  // While no active supervisor exists, a warning is shown and its button opens the form with the supervisor role chosen.
  it('warns while no supervisor is active and opens the form with that role chosen', async () => {
    // The only supervisor account is disabled, so no supervisor is active.
    mocked.users.mockResolvedValue([admin, account('eve', 'engineer'), account('former', 'supervisor', 'Disabled')]);
    // Draw the dashboard on the overview.
    renderDashboard('overview');
    // The warning appears.
    expect(await screen.findByText(noSupervisorNotice)).toBeTruthy();
    // Click the button that creates a supervisor.
    fireEvent.click(screen.getByRole('button', { name: 'Create supervisor account' }));
    // The form opens with the supervisor role already chosen.
    expect((screen.getByLabelText('Actor Role') as HTMLSelectElement).value).toBe('supervisor');
  });

  // A wrongly assigned role can be changed; the dashboard warns the person must sign in again, and the warning clears after saving.
  it('changes a wrongly assigned role and warns that the person must sign in again', async () => {
    // An engineer account that should be a supervisor.
    const misassigned = account('Supervisor', 'engineer');
    // The list holds the administrator and this account.
    mocked.users.mockResolvedValue([admin, misassigned]);
    // Saving returns the account with the submitted changes applied.
    mocked.updateUser.mockImplementation(async (_id, body) => ({ ...misassigned, ...body }) as User);
    // Draw the dashboard.
    renderDashboard();
    // Click the Edit button of the second account (the first row is the administrator).
    fireEvent.click((await screen.findAllByRole('button', { name: 'Edit' }))[1]);
    // The edit form is a dialog named after the account, for screen readers.
    expect(screen.getByRole('dialog', { name: `Edit Actor ${misassigned.username}` })).toBeTruthy();
    // Change the role to supervisor.
    fireEvent.change(screen.getByLabelText('Actor Role'), { target: { value: 'supervisor' } });
    // The sign-in-again notice appears.
    expect(screen.getByText(/sign in again to get the Maintenance Supervisor pages/)).toBeTruthy();

    // Save the change.
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    // Only the role was sent.
    await waitFor(() => expect(mocked.updateUser).toHaveBeenCalledWith('Supervisor', { role: 'supervisor' }));
    // The no-supervisor warning clears.
    await waitFor(() => expect(screen.queryByText(noSupervisorNotice)).toBeNull());
  });
});
