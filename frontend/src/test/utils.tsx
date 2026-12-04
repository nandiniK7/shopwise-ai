import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { vi } from "vitest";

import type { TokenResponse } from "@/lib/api/types";

export const USER = {
  id: "8d3c6f1e-0a4b-4c55-9a0e-2f6f3b1a9c11",
  email: "asha@example.com",
  display_name: "Asha Rao",
};

export function tokens(accessToken = "access-1"): TokenResponse {
  return { access_token: accessToken, token_type: "bearer", expires_in: 900, user: USER };
}

export function jsonResponse(status: number, body?: unknown, headers: Record<string, string> = {}) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

export function errorResponse(
  status: number,
  code: string,
  message = "error",
  details: { field: string; issue: string }[] = [],
  headers: Record<string, string> = {},
) {
  return jsonResponse(
    status,
    { error: { code, message, details, request_id: "req-123" } },
    headers,
  );
}

type Handler = (url: string, init: RequestInit) => Response | Promise<Response>;

/** Install a fetch mock routing by "METHOD /path". Unmatched calls fail loudly. */
export function mockFetch(routes: Record<string, Handler | Response[]>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = typeof input === "string" ? input : input.toString();
    const key = `${init.method ?? "GET"} ${url}`;
    const route = routes[key];
    if (!route) throw new Error(`Unexpected fetch: ${key}`);
    if (Array.isArray(route)) {
      const next = route.shift();
      if (!next) throw new Error(`No more responses queued for ${key}`);
      return next;
    }
    return route(url, init);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function callsTo(fetchMock: ReturnType<typeof mockFetch>, key: string) {
  return fetchMock.mock.calls.filter(([url, init]) => `${init?.method ?? "GET"} ${url}` === key);
}

export function renderWithQuery(ui: ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return {
    queryClient,
    ...render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>),
  };
}

/** Shared state for the next/navigation mock (see vi.mock calls in tests). */
export const navigation = {
  replace: vi.fn(),
  push: vi.fn(),
  pathname: "/dashboard",
  searchParams: new URLSearchParams(),
  params: {} as Record<string, string>,
  reset() {
    this.replace = vi.fn();
    this.push = vi.fn();
    this.pathname = "/dashboard";
    this.searchParams = new URLSearchParams();
    this.params = {};
  },
};

export const nextNavigationMock = () => ({
  useRouter: () => ({ replace: navigation.replace, push: navigation.push }),
  usePathname: () => navigation.pathname,
  useSearchParams: () => navigation.searchParams,
  useParams: () => navigation.params,
});
