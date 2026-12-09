// Runs before every frontend test file (configured in vite.config.ts as test.setupFiles).

// `afterEach` is the Vitest hook that runs code after each test.
import { afterEach } from 'vitest';
// `cleanup` removes everything a test rendered from the page.
import { cleanup } from '@testing-library/react';

// Unmount whatever a test rendered, so tests never see each other's page content.
afterEach(() => cleanup());

// Node 25 and later define their own localStorage, which stays undefined unless Node is started with
// --localstorage-file, and it hides the fake browser's storage. Vitest keeps the fake browser (jsdom) in the global
// `jsdom`, so the tests get its localStorage back, as a real browser would have it.
const fakeBrowser = (globalThis as unknown as { jsdom: { window: Window } }).jsdom.window;
// Replace the empty one with the fake browser's storage.
Object.defineProperty(globalThis, 'localStorage', { value: fakeBrowser.localStorage, configurable: true });
