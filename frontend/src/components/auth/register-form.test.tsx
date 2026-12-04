import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getAccessToken } from "@/lib/api/session";
import {
  USER,
  callsTo,
  errorResponse,
  jsonResponse,
  mockFetch,
  navigation,
  nextNavigationMock,
  renderWithQuery,
  tokens,
} from "@/test/utils";

import { RegisterForm } from "./register-form";

vi.mock("next/navigation", () => nextNavigationMock());
vi.mock("sonner", () => ({ toast: { success: vi.fn(), warning: vi.fn() } }));

const REGISTER = "POST /api/v1/auth/register";
const LOGIN = "POST /api/v1/auth/login";
const REFRESH = "POST /api/v1/auth/refresh";
const PASSWORD = "correct horse battery";
const CREATED = { ...USER, created_at: "2026-11-16T10:00:00Z" };

beforeEach(() => navigation.reset());

function routes(extra: Parameters<typeof mockFetch>[0] = {}) {
  return mockFetch({ [REFRESH]: [errorResponse(401, "invalid_refresh_token")], ...extra });
}

async function fill(values: Partial<Record<"name" | "email" | "password" | "confirm", string>>) {
  const user = userEvent.setup();
  if (values.name) await user.type(screen.getByLabelText("Name"), values.name);
  if (values.email) await user.type(screen.getByLabelText("Email"), values.email);
  if (values.password) await user.type(screen.getByLabelText("Password"), values.password);
  if (values.confirm) await user.type(screen.getByLabelText("Confirm password"), values.confirm);
  await user.click(screen.getByRole("button", { name: "Create account" }));
}

const COMPLETE = {
  name: "Asha Rao",
  email: "asha@example.com",
  password: PASSWORD,
  confirm: PASSWORD,
};

describe("RegisterForm", () => {
  it("shows the password rule as help text linked to the field", () => {
    routes();
    renderWithQuery(<RegisterForm />);
    expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(/At least 10 characters/);
  });

  it("validates every field before sending", async () => {
    const fetchMock = routes();
    renderWithQuery(<RegisterForm />);
    await fill({ email: "nope", password: "short", confirm: "different" });

    expect(await screen.findByText("Enter your name.")).toBeInTheDocument();
    expect(screen.getByText(/Enter a valid email address/)).toBeInTheDocument();
    expect(screen.getByText("Use at least 10 characters.")).toBeInTheDocument();
    expect(screen.getByText("Passwords don't match.")).toBeInTheDocument();
    expect(callsTo(fetchMock, REGISTER)).toHaveLength(0);
  });

  it("creates the account, signs in and opens the dashboard", async () => {
    const fetchMock = routes({
      [REGISTER]: [jsonResponse(201, CREATED)],
      [LOGIN]: [jsonResponse(200, tokens("jwt"))],
    });
    renderWithQuery(<RegisterForm />);

    await fill(COMPLETE);

    await vi.waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("/dashboard"));
    expect(JSON.parse(callsTo(fetchMock, REGISTER)[0][1]!.body as string)).toEqual({
      email: "asha@example.com",
      password: PASSWORD,
      display_name: "Asha Rao", // "Name" maps to the API's display_name
    });
    expect(getAccessToken()).toBe("jwt");
  });

  it("puts a duplicate-email error on the email field", async () => {
    routes({ [REGISTER]: [errorResponse(409, "conflict", "exists")] });
    renderWithQuery(<RegisterForm />);

    await fill(COMPLETE);

    expect(await screen.findByText(/already exists/)).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Email")).toHaveFocus();
  });

  it("maps API validation details (422) onto the matching fields", async () => {
    routes({
      [REGISTER]: [
        errorResponse(422, "validation_error", "Request validation failed.", [
          { field: "display_name", issue: "string should have at most 100 characters" },
        ]),
      ],
    });
    renderWithQuery(<RegisterForm />);

    await fill(COMPLETE);

    expect(
      await screen.findByText("String should have at most 100 characters"),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Name")).toHaveAttribute("aria-invalid", "true");
  });

  it("sends the user to log in if the account was created but signing in failed", async () => {
    routes({
      [REGISTER]: [jsonResponse(201, CREATED)],
      [LOGIN]: [errorResponse(429, "rate_limited")],
    });
    renderWithQuery(<RegisterForm />);

    await fill(COMPLETE);

    await vi.waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("/login"));
  });

  it("shows server errors that are not about a field", async () => {
    routes({ [REGISTER]: [errorResponse(503, "service_unavailable")] });
    renderWithQuery(<RegisterForm />);

    await fill(COMPLETE);

    expect(await screen.findByRole("alert")).toHaveTextContent("temporarily unavailable");
  });
});
