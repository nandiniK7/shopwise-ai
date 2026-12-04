/**
 * The browser-side session: who is signed in and the current access token.
 *
 * Security model (ADR-008, docs/architecture.md §5.1):
 * - The access token (15 min JWT) lives ONLY in this module's memory. It is never
 *   written to localStorage, sessionStorage, cookies or the URL, so an injected
 *   script cannot read it from storage and it disappears when the tab closes.
 * - The refresh token is an HttpOnly cookie scoped to /api/v1/auth. JavaScript
 *   cannot read it; the browser attaches it to refresh/logout calls.
 *
 * Refresh coordination: the backend treats a reused refresh token as theft and
 * revokes the whole session. Two refreshes racing with the same cookie would
 * look exactly like that. So:
 * - within a tab, concurrent callers share ONE in-flight refresh (single-flight);
 * - across tabs, refreshes take turns under a Web Lock. The cookie jar is shared,
 *   so the tab that waits uses the already-rotated cookie, never the old one.
 */
import { ApiError, networkError, toApiError } from "./errors";
import type { TokenResponse, UserSummary } from "./types";

export type SessionStatus = "loading" | "authenticated" | "unauthenticated" | "error";

export interface SessionSnapshot {
  status: SessionStatus;
  user: UserSummary | null;
  /** Set when status is "error": the session could not be checked (e.g. offline). */
  error: ApiError | null;
}

export type RefreshResult = "refreshed" | "expired";

export const REFRESH_LOCK_NAME = "shopwise:auth-refresh";
export const SESSION_CHANNEL_NAME = "shopwise:auth";
const REFRESH_URL = "/api/v1/auth/refresh";

type SessionMessage = { type: "logout" } | { type: "login" };

const INITIAL: SessionSnapshot = { status: "loading", user: null, error: null };

let accessToken: string | null = null;
let snapshot: SessionSnapshot = INITIAL;
let refreshInFlight: Promise<RefreshResult> | null = null;
let bootstrapStarted = false;
const listeners = new Set<() => void>();

function setSnapshot(next: SessionSnapshot): void {
  snapshot = next;
  listeners.forEach((listener) => listener());
}

/** For React's useSyncExternalStore. */
export const sessionStore = {
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  getSnapshot: (): SessionSnapshot => snapshot,
  getServerSnapshot: (): SessionSnapshot => INITIAL,
};

export function getAccessToken(): string | null {
  return accessToken;
}

// ------------------------------------------------------------------ cross-tab messages
function broadcast(message: SessionMessage): void {
  if (typeof BroadcastChannel === "undefined") return;
  const channel = new BroadcastChannel(SESSION_CHANNEL_NAME);
  channel.postMessage(message);
  channel.close();
}

/**
 * Follow sign-in/sign-out in other tabs. Returns an unsubscribe function.
 * Messages carry no tokens: a tab that hears "login" refreshes on its own.
 */
export function listenToOtherTabs(): () => void {
  if (typeof BroadcastChannel === "undefined") return () => {};
  const channel = new BroadcastChannel(SESSION_CHANNEL_NAME);
  channel.onmessage = (event: MessageEvent<SessionMessage>) => {
    if (event.data?.type === "logout") {
      clearSession();
    } else if (event.data?.type === "login" && snapshot.status !== "authenticated") {
      void refreshSession().catch(() => {});
    }
  };
  return () => channel.close();
}

// ------------------------------------------------------------------ transitions
/** Store a fresh login/refresh result. */
export function startSession(tokens: TokenResponse, { announce = false } = {}): void {
  accessToken = tokens.access_token;
  setSnapshot({ status: "authenticated", user: tokens.user, error: null });
  if (announce) broadcast({ type: "login" });
}

/** Forget the session in this tab only. */
export function clearSession(): void {
  accessToken = null;
  setSnapshot({ status: "unauthenticated", user: null, error: null });
}

/** Forget the session here and tell other tabs to do the same. */
export function endSessionEverywhere(): void {
  clearSession();
  broadcast({ type: "logout" });
}

export function updateSessionUser(user: UserSummary): void {
  if (snapshot.status === "authenticated") setSnapshot({ ...snapshot, user });
}

// ------------------------------------------------------------------ refresh
async function withCrossTabLock<T>(task: () => Promise<T>): Promise<T> {
  const locks = typeof navigator !== "undefined" ? navigator.locks : undefined;
  if (!locks?.request) return task(); // very old browsers: single-flight still applies
  // The lock is held until `task` settles; other tabs queue behind it.
  return await locks.request(REFRESH_LOCK_NAME, { mode: "exclusive" }, task);
}

async function performRefresh(): Promise<RefreshResult> {
  let response: Response;
  try {
    // credentials: "include" sends the HttpOnly cookie. The browser adds the
    // Origin header itself; the backend requires it (CSRF defence).
    response = await fetch(REFRESH_URL, {
      method: "POST",
      credentials: "include",
      headers: { Accept: "application/json" },
    });
  } catch {
    throw networkError();
  }
  if (response.ok) {
    startSession((await response.json()) as TokenResponse);
    return "refreshed";
  }
  if (response.status === 401) {
    // No cookie, expired, revoked or reused: the session is over.
    clearSession();
    return "expired";
  }
  // 403/429/5xx: we could not find out. Keep the current state; let the caller decide.
  throw await toApiError(response);
}

/**
 * Get a new access token using the refresh cookie. Every caller in this tab that
 * asks while a refresh is running receives the same promise.
 */
export function refreshSession(): Promise<RefreshResult> {
  refreshInFlight ??= withCrossTabLock(performRefresh).finally(() => {
    refreshInFlight = null;
  });
  return refreshInFlight;
}

/**
 * Restore the session after a page load (the access token is gone, the cookie
 * may still be valid). Idempotent: runs at most once until it succeeds.
 */
export function ensureSessionRestored(): void {
  if (bootstrapStarted || snapshot.status !== "loading") return;
  bootstrapStarted = true;
  refreshSession().catch((error: unknown) => {
    bootstrapStarted = false; // allow a retry
    setSnapshot({
      status: "error",
      user: null,
      error: error instanceof ApiError ? error : networkError(),
    });
  });
}

/** Retry restoring after an "error" status (e.g. the user pressed Retry). */
export function retrySessionRestore(): void {
  if (snapshot.status !== "error") return;
  setSnapshot(INITIAL);
  ensureSessionRestored();
}

/** Test-only: return the module to its initial state. */
export function resetSessionForTests(): void {
  accessToken = null;
  snapshot = INITIAL;
  refreshInFlight = null;
  bootstrapStarted = false;
  listeners.clear();
}
