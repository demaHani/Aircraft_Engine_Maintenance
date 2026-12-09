// Unit tests for the HTTP layer (api/client.ts and the sign-in calls of api/endpoints.ts): every request carries the
// app's header and no token, a rejected sign-in ends the session (a wrong password does not), and the tabs of one
// browser hear about each other's sign-ins and sign-outs.
// Run with npm test from the frontend folder.

// The test framework functions: grouping, one test, the checks, clean-up after each test, and fakes.
import { afterEach, describe, expect, it, vi } from 'vitest';
// The functions under test.
import { request, session } from './client';
// The sign-in calls, which announce their changes to the other tabs.
import { api } from './endpoints';

// The localStorage key that carries the announcements between tabs (the same text as in client.ts).
const SIGN_IN_CHANGED_KEY = 'aeroguard.sign-in-changed';

// Replaces the browser's fetch with a fake that answers `status` and the JSON `body`, and returns the fake so a test
// can look at the calls it received.
function answer(status: number, body: unknown) {
  // The fake: an answer object with the parts client.ts reads.
  const fetchMock = vi.fn(async (_url: string, _init: RequestInit) => ({ ok: status < 400, status, json: async () => body }));
  // Install it as the global fetch for this test.
  vi.stubGlobal('fetch', fetchMock);
  // Hand it back for the checks.
  return fetchMock;
}

// After each test: the real fetch again, no expiry handler, and empty storage.
afterEach(() => {
  // Undo vi.stubGlobal.
  vi.unstubAllGlobals();
  // Forget the handler a test registered.
  session.onExpired(() => {});
  // Remove the announcements a test wrote.
  localStorage.clear();
});

// The group of tests for request().
describe('request', () => {
  // The sign-in is the browser's HttpOnly cookie, so a request carries the app's header and never a token.
  it('sends the app header and the cookie, and never a token', async () => {
    // A successful answer.
    const fetchMock = answer(200, { ok: true });
    // A change request with a JSON body.
    await request('/fleet/analysis', { method: 'POST', body: { scope: 'all' } });
    // The address and the options fetch received.
    const [url, init] = fetchMock.mock.calls[0];
    // The backend address of the call.
    expect(url).toBe('/api/fleet/analysis');
    // The browser sends the cookie to this site only.
    expect(init.credentials).toBe('same-origin');
    // The app's header and the body's type, and nothing else (no Authorization header).
    expect(init.headers).toEqual({ 'X-Requested-With': 'AeroGuard', 'Content-Type': 'application/json' });
  });

  // A 401 on any call ends the session in this tab; on the sign-in call it only means a wrong password.
  it('ends the session on a rejected sign-in, but not on a wrong password', async () => {
    // The handler App registers.
    const expired = vi.fn();
    // Register it.
    session.onExpired(expired);
    // A wrong password on the sign-in page.
    answer(401, { error: { code: 'authentication_failed', message: 'Invalid credentials.' } });
    // The call fails with the backend's message...
    await expect(request('/auth/login', { method: 'POST', body: {} })).rejects.toThrow('Invalid credentials.');
    // ...and the session handler is not called.
    expect(expired).not.toHaveBeenCalled();
    // An expired sign-in on another call.
    answer(401, { error: { code: 'authentication_failed', message: 'Your session has expired. Please sign in again.' } });
    // The call fails with status 401...
    await expect(request('/engines')).rejects.toMatchObject({ status: 401 });
    // ...and the session ends.
    expect(expired).toHaveBeenCalledOnce();
  });
});

// The group of tests for the messages between the tabs of one browser.
describe('sign-in messages between tabs', () => {
  // Another tab's announcement reaches the handler; other storage keys do not; stopping ends the listening.
  it('runs the handler when another tab announces a change, until stopped', () => {
    // The handler App registers.
    const handler = vi.fn();
    // Start listening.
    const stop = session.onChangeElsewhere(handler);
    // A change to another feature's key.
    window.dispatchEvent(new StorageEvent('storage', { key: 'some.other.key' }));
    // Ignored.
    expect(handler).not.toHaveBeenCalled();
    // Another tab announces a sign-in change.
    window.dispatchEvent(new StorageEvent('storage', { key: SIGN_IN_CHANGED_KEY }));
    // The handler runs.
    expect(handler).toHaveBeenCalledOnce();
    // Stop listening.
    stop();
    // A later announcement...
    window.dispatchEvent(new StorageEvent('storage', { key: SIGN_IN_CHANGED_KEY }));
    // ...no longer reaches the handler.
    expect(handler).toHaveBeenCalledOnce();
  });

  // A successful sign-in and a sign-out are announced; a failed sign-in changes nothing, so it is not.
  it('announces sign-ins and sign-outs, but not failed sign-ins', async () => {
    // A wrong password.
    answer(401, { error: { code: 'authentication_failed', message: 'Invalid credentials.' } });
    // The sign-in fails.
    await expect(api.login('eng1', 'wrong')).rejects.toThrow('Invalid credentials.');
    // Nothing was announced.
    expect(localStorage.getItem(SIGN_IN_CHANGED_KEY)).toBeNull();
    // A correct password: the answer is the user.
    answer(200, { user: { id: 'u1', username: 'eng1' } });
    // The sign-in returns the user.
    await expect(api.login('eng1', 'right')).resolves.toEqual({ id: 'u1', username: 'eng1' });
    // The other tabs were told.
    expect(localStorage.getItem(SIGN_IN_CHANGED_KEY)).not.toBeNull();
    // Start again with empty storage.
    localStorage.clear();
    // The sign-out answer.
    answer(200, { ok: true });
    // Sign out.
    await api.logout();
    // The other tabs were told again.
    expect(localStorage.getItem(SIGN_IN_CHANGED_KEY)).not.toBeNull();
  });
});
