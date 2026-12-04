import { describe, expect, it, vi } from "vitest";

import { callsTo, errorResponse, jsonResponse, mockFetch, tokens } from "@/test/utils";

import { apiFetch } from "./client";
import { ApiError } from "./errors";
import { getAccessToken, sessionStore, startSession } from "./session";

const ME = "GET /api/v1/auth/me";
const REFRESH = "POST /api/v1/auth/refresh";
const OK_BODY = { ok: true };

function authHeader(call: unknown[]): string | null {
  const init = call[1] as RequestInit | undefined;
  return new Headers(init?.headers).get("Authorization");
}

describe("apiFetch: authenticated requests", () => {
  it("sends the in-memory bearer token, same-origin, with credentials", async () => {
    startSession(tokens("token-1"));
    const fetchMock = mockFetch({ [ME]: [jsonResponse(200, OK_BODY)] });

    await expect(apiFetch("/auth/me")).resolves.toEqual(OK_BODY);

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/auth/me"); // relative: goes through the Next.js proxy
    expect(init?.credentials).toBe("include");
    expect(authHeader(fetchMock.mock.calls[0])).toBe("Bearer token-1");
  });

  it("restores the session first when there is no token yet (page reload)", async () => {
    const fetchMock = mockFetch({
      [REFRESH]: [jsonResponse(200, tokens("restored"))],
      [ME]: [jsonResponse(200, OK_BODY)],
    });
    await apiFetch("/auth/me");
    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
      "/api/v1/auth/refresh",
      "/api/v1/auth/me",
    ]);
    expect(authHeader(fetchMock.mock.calls[1])).toBe("Bearer restored");
  });

  it("throws unauthenticated without calling the API when the session cannot be restored", async () => {
    const fetchMock = mockFetch({ [REFRESH]: [errorResponse(401, "invalid_refresh_token")] });
    await expect(apiFetch("/auth/me")).rejects.toMatchObject({ status: 401 });
    expect(callsTo(fetchMock, ME)).toHaveLength(0);
  });

  it("on 401 refreshes once and retries once with the new token", async () => {
    startSession(tokens("expired-token"));
    const fetchMock = mockFetch({
      [ME]: [errorResponse(401, "unauthenticated"), jsonResponse(200, OK_BODY)],
      [REFRESH]: [jsonResponse(200, tokens("new-token"))],
    });

    await expect(apiFetch("/auth/me")).resolves.toEqual(OK_BODY);

    expect(callsTo(fetchMock, REFRESH)).toHaveLength(1);
    const meCalls = callsTo(fetchMock, ME);
    expect(meCalls.map(authHeader)).toEqual(["Bearer expired-token", "Bearer new-token"]);
  });

  it("does not retry a second time when the retried request is rejected again", async () => {
    startSession(tokens("t1"));
    const fetchMock = mockFetch({
      [ME]: [errorResponse(401, "unauthenticated"), errorResponse(401, "unauthenticated")],
      [REFRESH]: [jsonResponse(200, tokens("t2"))],
    });

    await expect(apiFetch("/auth/me")).rejects.toMatchObject({ status: 401 });

    expect(callsTo(fetchMock, ME)).toHaveLength(2);
    expect(callsTo(fetchMock, REFRESH)).toHaveLength(1);
    // A brand-new token rejected = account disabled/deleted: the session ends.
    expect(sessionStore.getSnapshot().status).toBe("unauthenticated");
  });

  it("when refresh fails, ends the session and does not retry the request", async () => {
    startSession(tokens("t1"));
    const fetchMock = mockFetch({
      [ME]: [errorResponse(401, "unauthenticated")],
      [REFRESH]: [errorResponse(401, "invalid_refresh_token")],
    });

    await expect(apiFetch("/auth/me")).rejects.toMatchObject({ status: 401 });

    expect(callsTo(fetchMock, ME)).toHaveLength(1);
    expect(getAccessToken()).toBeNull();
    expect(sessionStore.getSnapshot().status).toBe("unauthenticated");
  });

  it("simultaneous 401s share a single refresh, then all succeed", async () => {
    startSession(tokens("stale"));
    const fetchMock = mockFetch({
      [REFRESH]: [jsonResponse(200, tokens("fresh"))],
      [ME]: (_url, init) =>
        new Headers(init.headers).get("Authorization") === "Bearer fresh"
          ? jsonResponse(200, OK_BODY)
          : errorResponse(401, "unauthenticated"),
    });

    const results = await Promise.all([
      apiFetch("/auth/me"),
      apiFetch("/auth/me"),
      apiFetch("/auth/me"),
    ]);

    expect(results).toEqual([OK_BODY, OK_BODY, OK_BODY]);
    expect(callsTo(fetchMock, REFRESH)).toHaveLength(1);
    expect(callsTo(fetchMock, ME)).toHaveLength(6); // 3 rejected + 3 retried
  });

  it("skips refreshing when another request already replaced the token", async () => {
    startSession(tokens("old"));
    const fetchMock = mockFetch({
      [ME]: (_url, init) => {
        if (new Headers(init.headers).get("Authorization") === "Bearer already-new") {
          return jsonResponse(200, OK_BODY);
        }
        // While this request was in flight, a parallel one refreshed the session.
        startSession(tokens("already-new"));
        return errorResponse(401, "unauthenticated");
      },
    });

    await expect(apiFetch("/auth/me")).resolves.toEqual(OK_BODY);

    expect(callsTo(fetchMock, REFRESH)).toHaveLength(0); // no extra rotation
    expect(callsTo(fetchMock, ME).map(authHeader)).toEqual(["Bearer old", "Bearer already-new"]);
  });
});

describe("apiFetch: unauthenticated requests (auth: false)", () => {
  it("never attaches a token and never refreshes on 401", async () => {
    startSession(tokens("t1"));
    const fetchMock = mockFetch({
      "POST /api/v1/auth/login": [
        errorResponse(401, "invalid_credentials", "Invalid email or password."),
      ],
    });

    await expect(
      apiFetch("/auth/login", { method: "POST", body: { email: "a", password: "b" }, auth: false }),
    ).rejects.toMatchObject({ code: "invalid_credentials" });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(authHeader(fetchMock.mock.calls[0])).toBeNull();
  });

  it("sends JSON bodies with a content type", async () => {
    const fetchMock = mockFetch({ "POST /api/v1/x": [jsonResponse(200, OK_BODY)] });
    await apiFetch("/x", { method: "POST", body: { a: 1 }, auth: false });
    const init = fetchMock.mock.calls[0][1];
    expect(init?.body).toBe('{"a":1}');
    expect(new Headers(init?.headers).get("Content-Type")).toBe("application/json");
  });
});

describe("apiFetch: error handling", () => {
  it("parses the error envelope, field details and request id", async () => {
    mockFetch({
      "POST /api/v1/x": [
        errorResponse(422, "validation_error", "Request validation failed.", [
          { field: "email", issue: "value is not a valid email address" },
        ]),
      ],
    });
    const error = (await apiFetch("/x", { method: "POST", body: {}, auth: false }).catch(
      (e: unknown) => e,
    )) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 422, code: "validation_error", requestId: "req-123" });
    expect(error.details).toEqual([
      { field: "email", issue: "value is not a valid email address" },
    ]);
  });

  it("reads Retry-After on 429", async () => {
    mockFetch({
      "POST /api/v1/x": [
        errorResponse(429, "rate_limited", "Too many", [], { "Retry-After": "42" }),
      ],
    });
    await expect(apiFetch("/x", { method: "POST", auth: false })).rejects.toMatchObject({
      status: 429,
      retryAfterSeconds: 42,
    });
  });

  it("copes with a non-JSON error page from a proxy", async () => {
    mockFetch({ "GET /api/v1/x": [new Response("<html>Bad gateway</html>", { status: 502 })] });
    await expect(apiFetch("/x", { auth: false })).rejects.toMatchObject({
      status: 502,
      code: "http_error",
    });
  });

  it("reports network failures as status 0", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(apiFetch("/x", { auth: false })).rejects.toMatchObject({
      status: 0,
      code: "network_error",
    });
  });

  it("passes aborts through untouched (TanStack Query cancellation)", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new DOMException("aborted", "AbortError")));
    await expect(apiFetch("/x", { auth: false })).rejects.toMatchObject({ name: "AbortError" });
  });

  it("returns undefined for 204 No Content", async () => {
    mockFetch({ "POST /api/v1/x": [new Response(null, { status: 204 })] });
    await expect(apiFetch("/x", { method: "POST", auth: false })).resolves.toBeUndefined();
  });
});
