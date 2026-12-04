/** /api/v1/auth endpoints (docs/api-specification.md §3). */
import { apiFetch } from "./client";
import { endSessionEverywhere, startSession } from "./session";
import type { LoginRequest, RegisterRequest, TokenResponse, UserResponse } from "./types";

/** Create an account. Does not sign in (the API keeps the two steps separate). */
export function register(input: RegisterRequest): Promise<UserResponse> {
  return apiFetch<UserResponse>("/auth/register", { method: "POST", body: input, auth: false });
}

/** Sign in: the access token goes to memory, the refresh cookie to the browser jar. */
export async function login(input: LoginRequest): Promise<TokenResponse> {
  const tokens = await apiFetch<TokenResponse>("/auth/login", {
    method: "POST",
    body: input,
    auth: false,
  });
  startSession(tokens, { announce: true });
  return tokens;
}

/**
 * Sign out: revoke the session server-side and forget it in every tab.
 * Local state is cleared even if the request fails (offline): the user asked to
 * leave, and the access token expires within 15 minutes regardless.
 */
export async function logout(): Promise<void> {
  try {
    await apiFetch<void>("/auth/logout", { method: "POST", auth: false });
  } finally {
    endSessionEverywhere();
  }
}

export function fetchCurrentUser(signal?: AbortSignal): Promise<UserResponse> {
  return apiFetch<UserResponse>("/auth/me", { signal });
}
