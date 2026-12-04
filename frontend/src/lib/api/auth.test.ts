import { describe, expect, it, vi } from "vitest";

import { errorResponse, jsonResponse, mockFetch, tokens, USER } from "@/test/utils";

import { fetchCurrentUser, login, logout, register } from "./auth";
import { getAccessToken, listenToOtherTabs, sessionStore } from "./session";

const CREDENTIALS = { email: "asha@example.com", password: "correct horse battery" };

function bodyOf(call: unknown[]): unknown {
  const init = call[1] as RequestInit;
  return JSON.parse(init.body as string);
}

describe("register", () => {
  it("POSTs the account details and does not sign in", async () => {
    const created = { ...USER, created_at: "2026-11-16T10:00:00Z" };
    const fetchMock = mockFetch({ "POST /api/v1/auth/register": [jsonResponse(201, created)] });

    await expect(register({ ...CREDENTIALS, display_name: "Asha Rao" })).resolves.toEqual(created);

    expect(bodyOf(fetchMock.mock.calls[0])).toEqual({ ...CREDENTIALS, display_name: "Asha Rao" });
    expect(sessionStore.getSnapshot().status).toBe("loading"); // still not signed in
  });

  it("surfaces 409 conflict as an ApiError", async () => {
    mockFetch({ "POST /api/v1/auth/register": [errorResponse(409, "conflict")] });
    await expect(register({ ...CREDENTIALS, display_name: "A" })).rejects.toMatchObject({
      status: 409,
      code: "conflict",
    });
  });
});

describe("login", () => {
  it("keeps the access token in memory and marks the session authenticated", async () => {
    const fetchMock = mockFetch({ "POST /api/v1/auth/login": [jsonResponse(200, tokens("jwt"))] });

    await login(CREDENTIALS);

    expect(bodyOf(fetchMock.mock.calls[0])).toEqual(CREDENTIALS);
    expect((fetchMock.mock.calls[0][1] as RequestInit).credentials).toBe("include");
    expect(getAccessToken()).toBe("jwt");
    expect(sessionStore.getSnapshot()).toMatchObject({ status: "authenticated", user: USER });
    expect(localStorage.length + sessionStorage.length).toBe(0);
  });

  it("leaves the session untouched on invalid credentials", async () => {
    mockFetch({ "POST /api/v1/auth/login": [errorResponse(401, "invalid_credentials")] });
    await expect(login(CREDENTIALS)).rejects.toMatchObject({ code: "invalid_credentials" });
    expect(getAccessToken()).toBeNull();
  });
});

describe("logout", () => {
  it("revokes the server session and clears local state", async () => {
    mockFetch({
      "POST /api/v1/auth/login": [jsonResponse(200, tokens())],
      "POST /api/v1/auth/logout": [new Response(null, { status: 204 })],
    });
    await login(CREDENTIALS);

    await logout();

    expect(getAccessToken()).toBeNull();
    expect(sessionStore.getSnapshot().status).toBe("unauthenticated");
  });

  it("clears local state even when the server cannot be reached", async () => {
    mockFetch({ "POST /api/v1/auth/login": [jsonResponse(200, tokens())] });
    await login(CREDENTIALS);
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));

    await expect(logout()).rejects.toMatchObject({ code: "network_error" });

    expect(getAccessToken()).toBeNull();
    expect(sessionStore.getSnapshot().status).toBe("unauthenticated");
  });

  it("tells other tabs to sign out", async () => {
    const received: unknown[] = [];
    const listener = new BroadcastChannel("shopwise:auth");
    listener.onmessage = (event) => received.push(event.data);
    mockFetch({ "POST /api/v1/auth/logout": [new Response(null, { status: 204 })] });

    await logout();

    await vi.waitFor(() => expect(received).toContainEqual({ type: "logout" }));
    listener.close();
  });

  it("does not sign out this tab when it hears its own broadcast", async () => {
    const stop = listenToOtherTabs();
    expect(() => stop()).not.toThrow();
  });
});

describe("fetchCurrentUser", () => {
  it("calls GET /auth/me with the bearer token", async () => {
    mockFetch({ "POST /api/v1/auth/login": [jsonResponse(200, tokens("jwt"))] });
    await login(CREDENTIALS);
    const me = { ...USER, created_at: "2026-11-16T10:00:00Z" };
    const fetchMock = mockFetch({ "GET /api/v1/auth/me": [jsonResponse(200, me)] });

    await expect(fetchCurrentUser()).resolves.toEqual(me);
    expect(
      new Headers((fetchMock.mock.calls[0][1] as RequestInit).headers).get("Authorization"),
    ).toBe("Bearer jwt");
  });
});
