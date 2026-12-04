import { afterEach, describe, expect, it, vi } from "vitest";

import { callsTo, errorResponse, jsonResponse, mockFetch, tokens } from "@/test/utils";

import { ApiError } from "./errors";
import {
  REFRESH_LOCK_NAME,
  endSessionEverywhere,
  ensureSessionRestored,
  getAccessToken,
  listenToOtherTabs,
  refreshSession,
  retrySessionRestore,
  sessionStore,
  startSession,
} from "./session";

const REFRESH = "POST /api/v1/auth/refresh";

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
}

function installLocks(locks: unknown) {
  Object.defineProperty(navigator, "locks", { value: locks, configurable: true });
}

afterEach(() => {
  // Remove any fake Web Locks implementation installed by a test.
  Reflect.deleteProperty(navigator, "locks");
});

describe("refreshSession (within one tab)", () => {
  it("shares one in-flight refresh between simultaneous callers", async () => {
    const response = deferred<Response>();
    const fetchMock = mockFetch({ [REFRESH]: () => response.promise });

    const calls = [refreshSession(), refreshSession(), refreshSession()];
    response.resolve(jsonResponse(200, tokens("fresh")));

    await expect(Promise.all(calls)).resolves.toEqual(["refreshed", "refreshed", "refreshed"]);
    expect(callsTo(fetchMock, REFRESH)).toHaveLength(1);
    expect(getAccessToken()).toBe("fresh");
    expect(sessionStore.getSnapshot().status).toBe("authenticated");
  });

  it("starts a new refresh once the previous one has settled", async () => {
    const fetchMock = mockFetch({
      [REFRESH]: [jsonResponse(200, tokens("a")), jsonResponse(200, tokens("b"))],
    });
    await refreshSession();
    await refreshSession();
    expect(callsTo(fetchMock, REFRESH)).toHaveLength(2);
    expect(getAccessToken()).toBe("b");
  });

  it("sends the cookie (credentials: include) and never a body or token", async () => {
    const fetchMock = mockFetch({ [REFRESH]: [jsonResponse(200, tokens())] });
    await refreshSession();
    const [, init] = fetchMock.mock.calls[0];
    expect(init?.credentials).toBe("include");
    expect(init?.body).toBeUndefined();
    expect(new Headers(init?.headers).has("Authorization")).toBe(false);
  });

  it("ends the session when the refresh token is rejected (401)", async () => {
    startSession(tokens("old"));
    mockFetch({ [REFRESH]: [errorResponse(401, "invalid_refresh_token")] });
    await expect(refreshSession()).resolves.toBe("expired");
    expect(getAccessToken()).toBeNull();
    expect(sessionStore.getSnapshot()).toMatchObject({ status: "unauthenticated", user: null });
  });

  it("keeps the session on transient failures (429/5xx) and reports them", async () => {
    startSession(tokens("still-valid"));
    mockFetch({ [REFRESH]: [errorResponse(503, "service_unavailable")] });
    await expect(refreshSession()).rejects.toMatchObject({ status: 503 });
    expect(getAccessToken()).toBe("still-valid");
  });

  it("turns a network failure into an ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const error = await refreshSession().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 0, code: "network_error" });
  });

  it("runs under the cross-tab Web Lock when available", async () => {
    const request = vi.fn((_name: string, _options: unknown, task: () => Promise<unknown>) =>
      task(),
    );
    installLocks({ request });
    mockFetch({ [REFRESH]: [jsonResponse(200, tokens())] });
    await refreshSession();
    expect(request).toHaveBeenCalledWith(
      REFRESH_LOCK_NAME,
      { mode: "exclusive" },
      expect.any(Function),
    );
  });
});

// ------------------------------------------------------------------ two tabs
/**
 * A fake backend with the real rotation rules: each refresh rotates the cookie;
 * presenting an already-rotated cookie revokes the whole family (reuse = theft).
 * The cookie jar is shared, as it is between real tabs.
 */
function fakeAuthServer() {
  const state = { jar: "cookie-1", generation: 1, familyRevoked: false, seen: [] as string[] };
  const used = new Set<string>();
  const fetchMock = vi.fn(async () => {
    const presented = state.jar; // the browser attaches the jar's cookie when sending
    state.seen.push(presented);
    await new Promise((resolve) => setTimeout(resolve, 15)); // latency: requests overlap
    if (state.familyRevoked || used.has(presented)) {
      state.familyRevoked = true;
      return errorResponse(401, "invalid_refresh_token");
    }
    used.add(presented);
    state.generation += 1;
    state.jar = `cookie-${state.generation}`;
    return jsonResponse(200, tokens(`access-${state.generation}`));
  });
  vi.stubGlobal("fetch", fetchMock);
  return state;
}

/** A minimal exclusive Web Lock shared by all "tabs" (a promise-chain mutex). */
function sharedLocks() {
  let tail: Promise<unknown> = Promise.resolve();
  return {
    request: (_name: string, _options: unknown, task: () => Promise<unknown>) => {
      const run = tail.then(task);
      tail = run.catch(() => {});
      return run;
    },
  };
}

async function openTab() {
  vi.resetModules(); // a fresh copy of the module = a separate tab's memory
  return import("./session");
}

describe("refresh across tabs", () => {
  it("serialises refreshes so a second tab never replays a rotated cookie", async () => {
    installLocks(sharedLocks());
    const server = fakeAuthServer();
    const [tabA, tabB] = [await openTab(), await openTab()];

    const results = await Promise.all([tabA.refreshSession(), tabB.refreshSession()]);

    expect(results).toEqual(["refreshed", "refreshed"]);
    expect(server.familyRevoked).toBe(false);
    expect(server.seen).toEqual(["cookie-1", "cookie-2"]); // B used A's rotated cookie
  });

  it("without the lock, simultaneous refreshes trip reuse detection (the bug the lock prevents)", async () => {
    const server = fakeAuthServer(); // no navigator.locks installed
    const [tabA, tabB] = [await openTab(), await openTab()];

    const results = await Promise.all([tabA.refreshSession(), tabB.refreshSession()]);

    expect(server.seen).toEqual(["cookie-1", "cookie-1"]);
    expect(results).toContain("expired");
    expect(server.familyRevoked).toBe(true);
  });

  it("logging out in one tab signs out the others", async () => {
    const [tabA, tabB] = [await openTab(), await openTab()];
    tabA.startSession(tokens("a"));
    tabB.startSession(tokens("b"));
    const stop = tabB.listenToOtherTabs();

    tabA.endSessionEverywhere();

    await vi.waitFor(() => expect(tabB.sessionStore.getSnapshot().status).toBe("unauthenticated"));
    expect(tabB.getAccessToken()).toBeNull();
    stop();
  });

  it("a login broadcast makes a signed-out tab restore the session itself", async () => {
    const fetchMock = mockFetch({ [REFRESH]: [jsonResponse(200, tokens("restored"))] });
    const [tabA, tabB] = [await openTab(), await openTab()];
    tabB.endSessionEverywhere(); // B starts signed out (broadcast reaches nobody yet)
    const stop = tabB.listenToOtherTabs();

    tabA.startSession(tokens("a"), { announce: true });

    await vi.waitFor(() => expect(tabB.getAccessToken()).toBe("restored"));
    expect(callsTo(fetchMock, REFRESH)).toHaveLength(1);
    stop();
  });
});

// ------------------------------------------------------------------ restore on page load
describe("ensureSessionRestored", () => {
  it("restores once, however many components ask", async () => {
    const fetchMock = mockFetch({ [REFRESH]: [jsonResponse(200, tokens())] });
    ensureSessionRestored();
    ensureSessionRestored();
    await vi.waitFor(() => expect(sessionStore.getSnapshot().status).toBe("authenticated"));
    expect(callsTo(fetchMock, REFRESH)).toHaveLength(1);
  });

  it("reports an error state when the server can't be reached, and can retry", async () => {
    mockFetch({
      [REFRESH]: [errorResponse(503, "service_unavailable"), jsonResponse(200, tokens())],
    });
    ensureSessionRestored();
    await vi.waitFor(() => expect(sessionStore.getSnapshot().status).toBe("error"));
    expect(sessionStore.getSnapshot().error?.code).toBe("service_unavailable");

    retrySessionRestore();
    await vi.waitFor(() => expect(sessionStore.getSnapshot().status).toBe("authenticated"));
  });

  it("does nothing after a session is already established", () => {
    const fetchMock = mockFetch({});
    startSession(tokens());
    ensureSessionRestored();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("token storage", () => {
  it("never writes the access token to web storage or cookies", async () => {
    mockFetch({ [REFRESH]: [jsonResponse(200, tokens("secret-access-token"))] });
    await refreshSession();
    const stored = [
      ...Object.values({ ...localStorage }),
      ...Object.values({ ...sessionStorage }),
      document.cookie,
    ].join(" ");
    expect(stored).not.toContain("secret-access-token");
    expect(getAccessToken()).toBe("secret-access-token");
  });

  it("endSessionEverywhere forgets the token", () => {
    startSession(tokens("x"));
    endSessionEverywhere();
    expect(getAccessToken()).toBeNull();
  });
});

describe("listenToOtherTabs", () => {
  it("returns a working unsubscribe function", () => {
    const stop = listenToOtherTabs();
    expect(() => stop()).not.toThrow();
  });
});
