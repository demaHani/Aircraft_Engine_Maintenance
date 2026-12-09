// Unit tests for hooks/useNotifications.ts: the inbox lists the newest notifications and 100 more on request, and its
// unread and total counts cover the whole inbox (from the server) and stay right as notifications are read.
// Run with npm test from the frontend folder.

// The test framework functions: grouping, one test, the checks, set-up before each test, and fakes.
import { beforeEach, describe, expect, it, vi } from 'vitest';
// Run a hook in a fake component, wrap state changes, and wait for an asynchronous result.
import { act, renderHook, waitFor } from '@testing-library/react';
// The API module, replaced by fakes below.
import { api } from '../api/endpoints';
// The sample notification builder.
import { notification } from '../test/fixtures';
// The hook under test.
import { useNotifications } from './useNotifications';

// Replace the inbox calls with fakes, so no request leaves the test.
vi.mock('../api/endpoints', () => ({ api: { notifications: vi.fn(), markRead: vi.fn(), markAllRead: vi.fn(), acknowledge: vi.fn() } }));
// The fakes, with their types.
const mocked = vi.mocked(api);

// The group of tests for the inbox hook.
describe('useNotifications', () => {
  // Before each test: an inbox of 404 unread notifications, of which the server lists the newest `limit`.
  beforeEach(() => {
    // The newest `limit` of 404 notifications, with the counts of all of them.
    mocked.notifications.mockImplementation(async limit => ({
      // One sample notification per listed place, each with its own id.
      notifications: Array.from({ length: Math.min(limit, 404) }, (_, i) => notification({ id: `n${i}` })),
      // All 404 are unread.
      unread: 404, total: 404,
    }));
    // Marking read succeeds.
    mocked.markRead.mockResolvedValue({ ok: true });
    // Marking everything read succeeds.
    mocked.markAllRead.mockResolvedValue({ ok: true });
  });

  // The badge counts the whole inbox, not the 100 listed; older ones are listed on request; reading lowers the count.
  it('counts the whole inbox, lists 100 more on request, and lowers the count as notifications are read', async () => {
    // Run the hook as for a signed-in user.
    const { result } = renderHook(() => useNotifications(true));
    // The first load lists the newest 100.
    await waitFor(() => expect(result.current.items).toHaveLength(100));
    // The counts cover all 404.
    expect([result.current.unread, result.current.total]).toEqual([404, 404]);
    // The server was asked for 100.
    expect(mocked.notifications).toHaveBeenLastCalledWith(100);
    // The person asks for older notifications.
    act(() => result.current.showOlder());
    // 200 are listed now.
    await waitFor(() => expect(result.current.items).toHaveLength(200));
    // The server was asked for 200.
    expect(mocked.notifications).toHaveBeenLastCalledWith(200);
    // Reading one unread notification lowers the count at once.
    await act(() => result.current.markRead('n0'));
    // One fewer unread.
    expect(result.current.unread).toBe(403);
    // Reading it again changes nothing.
    await act(() => result.current.markRead('n0'));
    // Still 403.
    expect(result.current.unread).toBe(403);
    // Reading everything clears the count, listed or not.
    await act(() => result.current.markAllRead());
    // Nothing unread.
    expect(result.current.unread).toBe(0);
  });
});
