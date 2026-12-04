/**
 * The one way the app talks to the backend.
 *
 * - Same-origin: paths are relative to /api/v1 on this site; Next.js forwards them
 *   to FastAPI (next.config.ts), so cookies stay first-party.
 * - Authenticated requests carry `Authorization: Bearer <in-memory token>`.
 * - On 401, the session is refreshed (shared single-flight refresh) and the request
 *   is retried exactly once. If refreshing fails, the session ends and the error
 *   propagates; route guards then send the user to /login.
 */
import { ApiError, networkError, toApiError } from "./errors";
import { clearSession, getAccessToken, refreshSession } from "./session";

export const API_BASE = "/api/v1";

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  /** Send the access token and refresh on 401 (default true). */
  auth?: boolean;
  signal?: AbortSignal;
}

function unauthenticated(): ApiError {
  return new ApiError(401, "unauthenticated", "Your session has ended. Please log in again.");
}

async function send(path: string, options: RequestOptions, token: string | null) {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  try {
    return await fetch(`${API_BASE}${path}`, {
      method: options.method ?? "GET",
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      credentials: "include",
      signal: options.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw networkError();
  }
}

async function readBody<T>(response: Response): Promise<T> {
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const auth = options.auth ?? true;

  if (!auth) {
    const response = await send(path, options, null);
    if (!response.ok) throw await toApiError(response);
    return readBody<T>(response);
  }

  // After a page load there is no token yet: restore it before the first call.
  if (getAccessToken() === null && (await refreshSession()) === "expired") {
    throw unauthenticated();
  }

  const tokenUsed = getAccessToken();
  let response = await send(path, options, tokenUsed);

  if (response.status === 401) {
    // If another request already refreshed while this one was in flight, the
    // token has changed: just retry with it instead of rotating again.
    const tokenChanged = getAccessToken() !== null && getAccessToken() !== tokenUsed;
    if (!tokenChanged && (await refreshSession()) === "expired") {
      throw await toApiError(response);
    }
    response = await send(path, options, getAccessToken()); // the one retry
    if (response.status === 401) {
      // A brand-new token was rejected: the account was disabled or deleted.
      clearSession();
    }
  }

  if (!response.ok) throw await toApiError(response);
  return readBody<T>(response);
}
