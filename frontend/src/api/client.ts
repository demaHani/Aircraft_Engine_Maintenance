// The one place that talks HTTP: adds the app's header, reads the backend's error format, and handles an ended sign-in.
// Nothing else in the frontend calls fetch(); endpoints.ts builds every backend call on request() and download().
//
// The sign-in itself is an HttpOnly cookie that the backend sets and the browser sends back by itself: no script on
// the page, this one included, can read it. All tabs of the browser share it, so a tab that signs in or out tells the
// others (session.announceChange), and they follow.

// The header sent with every request. A page of another site may add a custom header only when the server allows it,
// which AeroGuard's never does, so the backend refuses any change request without it (cross-site request forgery).
const APP_HEADER = { 'X-Requested-With': 'AeroGuard' };
// The localStorage key that tells this browser's other tabs that the sign-in changed. It holds a time, never a secret.
const SIGN_IN_CHANGED_KEY = 'aeroguard.sign-in-changed';

// An error raised for any failed call. `status` is the HTTP number, `code` the backend's machine code, and the message is readable.
export class ApiError extends Error {
  // The constructor takes the message, status and code, and stores the status and code on the object.
  constructor(message: string, readonly status: number, readonly code: string) {
    // Pass the message to the standard Error class.
    super(message);
  }
}

// The function App.tsx registers to run when the server rejects the sign-in (send the user to sign-in).
let onUnauthorized: (() => void) | null = null;

// The session object: the handler for an ended sign-in, and the messages between the browser's tabs.
export const session = {
  /** Called when the server rejects the sign-in (expired, signed out elsewhere, account disabled, role changed). */
  onExpired(handler: () => void) {
    // Remember the handler, so a later rejected sign-in can call it.
    onUnauthorized = handler;
  },
  /** Tell this browser's other tabs that the sign-in changed (endpoints.ts calls it after a sign-in or sign-out). */
  announceChange() {
    // Writing a new value fires a "storage" event in every other tab of this site; storage can be blocked (private
    // mode), and the other tabs then notice at their next request instead.
    try { localStorage.setItem(SIGN_IN_CHANGED_KEY, String(Date.now())); } catch { /* the other tabs notice later */ }
  },
  /** Run `handler` whenever another tab announces a change; returns the function that stops listening. */
  onChangeElsewhere(handler: () => void): () => void {
    // The listener reacts to this key only (other keys belong to other features).
    const listener = (event: StorageEvent) => { if (event.key === SIGN_IN_CHANGED_KEY) handler(); };
    // The browser fires "storage" in the tabs that did not write the value.
    window.addEventListener('storage', listener);
    // The clean-up function removes the listener again.
    return () => window.removeEventListener('storage', listener);
  },
};

// The options a request may take: the HTTP method (GET by default) and an optional body.
interface RequestOptions {
  // The allowed HTTP methods; GET when none is given.
  method?: 'GET' | 'POST' | 'PATCH';
  // An optional body to send with the request.
  body?: unknown;
}

/** Turn the body into what fetch() sends: FormData as-is, anything else as JSON text. */
function encode(body: unknown, headers: Record<string, string>): BodyInit | undefined {
  // No body: nothing to send.
  if (body === undefined) return undefined;
  // A file upload already has the right format; the browser adds the multipart boundary itself.
  if (body instanceof FormData) return body; // the browser sets the multipart boundary itself
  // Any other body is JSON, so the header says so.
  headers['Content-Type'] = 'application/json';
  // Convert the object to JSON text.
  return JSON.stringify(body);
}

/** Make the HTTP call; throw an ApiError with a readable message for network problems and error answers. */
async function send(path: string, { method = 'GET', body }: RequestOptions): Promise<Response> {
  // The headers to send: the app's header, plus the body's type (added by encode).
  const headers: Record<string, string> = { ...APP_HEADER };
  // The response, filled in below.
  let response: Response;
  // A network failure (no connection, server down) throws; it is turned into a readable error.
  try {
    // Send the request to /api plus the path, with the method, headers and encoded body. credentials 'same-origin'
    // (also fetch's default) makes the browser send the sign-in cookie with requests to this site only.
    response = await fetch(`/api${path}`, { method, headers, body: encode(body, headers), credentials: 'same-origin' });
  // fetch itself failed: the server could not be reached.
  } catch {
    // Tell the user the server could not be reached.
    throw new ApiError('The server could not be reached. Check your connection and try again.', 0, 'network_error');
  }
  // Any answer that is not a success (2xx) is turned into an error.
  if (!response.ok) {
    // Read the error body as JSON; a body that is not JSON becomes null.
    const payload = await response.json().catch(() => null);
    // The inner error object, if the backend sent one.
    const error = payload?.error;
    // A rejected sign-in ends the session in this tab; on the sign-in page a 401 only means a wrong password.
    if (response.status === 401 && path !== '/auth/login') onUnauthorized?.();
    // Throw the readable message, or a generic one with the status number when none was sent.
    throw new ApiError(error?.message ?? `Request failed (${response.status}).`, response.status, error?.code ?? 'error');
  }
  // Success: hand the response back to the caller.
  return response;
}

/** Call the backend and return its JSON answer, typed as T. */
export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  // Send the request and wait for the response.
  const response = await send(path, options);
  // Read the JSON body and tell TypeScript its shape is T.
  return (await response.json()) as T;
}

/** Fetch a file (the browser sends the sign-in cookie) and hand it to the browser as a download. */
export async function download(path: string, fallbackName: string): Promise<void> {
  // Send the request like any other.
  const response = await send(path, {});
  // The Content-Disposition header holds the file name the backend chose; empty when missing.
  const disposition = response.headers.get('Content-Disposition') ?? '';
  // Take the file name the backend chose, for example attachment; filename="AeroGuard_FD001_7_2026-12-02.pdf".
  const filename = /filename="?([^";]+)"?/.exec(disposition)?.[1] ?? fallbackName;
  // Turn the response body into a file-like blob and make a temporary link to it.
  const url = URL.createObjectURL(await response.blob());
  // A temporary invisible link, clicked by code, makes the browser save the file.
  const link = document.createElement('a');
  // The link points at the file data.
  link.href = url;
  // The link's download name is the file name.
  link.download = filename;
  // The link must be in the page for click() to work in every browser.
  document.body.appendChild(link);
  // Click it, which starts the download.
  link.click();
  // Remove the temporary link from the page.
  link.remove();
  // Free the temporary link to the file data.
  URL.revokeObjectURL(url);
}
