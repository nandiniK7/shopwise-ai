import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getAccessToken } from "@/lib/api/session";
import {
  callsTo,
  errorResponse,
  jsonResponse,
  mockFetch,
  navigation,
  nextNavigationMock,
  renderWithQuery,
  tokens,
} from "@/test/utils";

import { LoginForm } from "./login-form";

vi.mock("next/navigation", () => nextNavigationMock());
vi.mock("sonner", () => ({ toast: { success: vi.fn(), warning: vi.fn() } }));

const LOGIN = "POST /api/v1/auth/login";
const REFRESH = "POST /api/v1/auth/refresh";

beforeEach(() => navigation.reset());

/** The form restores the session on mount (to redirect signed-in users); answer "no session". */
function routes(extra: Parameters<typeof mockFetch>[0] = {}) {
  return mockFetch({ [REFRESH]: [errorResponse(401, "invalid_refresh_token")], ...extra });
}

async function fillAndSubmit(email: string, password: string) {
  const user = userEvent.setup();
  if (email) await user.type(screen.getByLabelText("Email"), email);
  if (password) await user.type(screen.getByLabelText("Password"), password);
  await user.click(screen.getByRole("button", { name: "Log in" }));
  return user;
}

describe("LoginForm", () => {
  it("has labelled fields that a keyboard user can reach in order", async () => {
    routes();
    renderWithQuery(<LoginForm />);
    const user = userEvent.setup();
    await user.tab();
    expect(screen.getByLabelText("Email")).toHaveFocus();
    await user.tab();
    expect(screen.getByLabelText("Password")).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: "Show password" })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: "Log in" })).toHaveFocus();
  });

  it("validates before sending anything", async () => {
    const fetchMock = routes();
    renderWithQuery(<LoginForm />);
    await fillAndSubmit("", "");

    expect(await screen.findByText("Enter your email address.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("Enter your email address.");
    expect(callsTo(fetchMock, LOGIN)).toHaveLength(0);
  });

  it("toggles password visibility", async () => {
    routes();
    renderWithQuery(<LoginForm />);
    const user = userEvent.setup();
    const password = screen.getByLabelText("Password");
    expect(password).toHaveAttribute("type", "password");

    await user.click(screen.getByRole("button", { name: "Show password" }));
    expect(password).toHaveAttribute("type", "text");
    expect(screen.getByRole("button", { name: "Hide password" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    await user.click(screen.getByRole("button", { name: "Hide password" }));
    expect(password).toHaveAttribute("type", "password");
  });

  it("signs in against the API and goes to the requested page", async () => {
    navigation.searchParams = new URLSearchParams({ next: "/lists/42" });
    const fetchMock = routes({ [LOGIN]: [jsonResponse(200, tokens("jwt"))] });
    renderWithQuery(<LoginForm />);

    await fillAndSubmit("  Asha@Example.com ", "correct horse battery");

    await vi.waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("/lists/42"));
    const body = JSON.parse(callsTo(fetchMock, LOGIN)[0][1]!.body as string);
    expect(body).toEqual({ email: "Asha@Example.com", password: "correct horse battery" });
    expect(getAccessToken()).toBe("jwt");
  });

  it("ignores a malicious ?next= and goes to the dashboard instead", async () => {
    navigation.searchParams = new URLSearchParams({ next: "https://evil.example" });
    routes({ [LOGIN]: [jsonResponse(200, tokens())] });
    renderWithQuery(<LoginForm />);

    await fillAndSubmit("asha@example.com", "correct horse battery");

    await vi.waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("/dashboard"));
  });

  it("shows the API's invalid-credentials message", async () => {
    routes({
      [LOGIN]: [errorResponse(401, "invalid_credentials", "Invalid email or password.")],
    });
    renderWithQuery(<LoginForm />);

    await fillAndSubmit("asha@example.com", "wrong password");

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("explains rate limiting with the wait time", async () => {
    routes({ [LOGIN]: [errorResponse(429, "rate_limited", "x", [], { "Retry-After": "30" })] });
    renderWithQuery(<LoginForm />);

    await fillAndSubmit("asha@example.com", "whatever");

    expect(await screen.findByRole("alert")).toHaveTextContent("wait 30 seconds");
  });

  it("explains when the server is unreachable", async () => {
    routes();
    renderWithQuery(<LoginForm />);
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await fillAndSubmit("asha@example.com", "whatever");

    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach ShopWise");
  });

  it("redirects a user who is already signed in", async () => {
    mockFetch({ [REFRESH]: [jsonResponse(200, tokens())] });
    renderWithQuery(<LoginForm />);
    await vi.waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("/dashboard"));
  });
});
