import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { clearSession, startSession } from "@/lib/api/session";
import {
  errorResponse,
  jsonResponse,
  mockFetch,
  navigation,
  nextNavigationMock,
  tokens,
} from "@/test/utils";

import { RequireAuth } from "./require-auth";

vi.mock("next/navigation", () => nextNavigationMock());

const REFRESH = "POST /api/v1/auth/refresh";

beforeEach(() => {
  navigation.reset();
  navigation.pathname = "/dashboard";
});

const Protected = () => (
  <RequireAuth>
    <p>secret dashboard</p>
  </RequireAuth>
);

describe("RequireAuth", () => {
  it("shows a loader while the session is being restored, then the page", async () => {
    let respond!: (response: Response) => void;
    mockFetch({ [REFRESH]: () => new Promise<Response>((resolve) => (respond = resolve)) });
    render(<Protected />);

    expect(screen.getByRole("status")).toHaveTextContent("Restoring your session");
    expect(screen.queryByText("secret dashboard")).not.toBeInTheDocument();

    await act(async () => respond(jsonResponse(200, tokens())));
    expect(await screen.findByText("secret dashboard")).toBeInTheDocument();
  });

  it("redirects to login (remembering the page) when there is no session", async () => {
    mockFetch({ [REFRESH]: [errorResponse(401, "invalid_refresh_token")] });
    render(<Protected />);

    await vi.waitFor(() =>
      expect(navigation.replace).toHaveBeenCalledWith("/login?next=%2Fdashboard"),
    );
    expect(screen.queryByText("secret dashboard")).not.toBeInTheDocument();
  });

  it("hides the page as soon as the session ends (e.g. logout in another tab)", async () => {
    mockFetch({});
    startSession(tokens());
    render(<Protected />);
    expect(screen.getByText("secret dashboard")).toBeInTheDocument();

    act(() => clearSession());

    expect(screen.queryByText("secret dashboard")).not.toBeInTheDocument();
    await vi.waitFor(() => expect(navigation.replace).toHaveBeenCalled());
  });

  it("offers a retry when the session could not be checked", async () => {
    mockFetch({
      [REFRESH]: [errorResponse(503, "service_unavailable"), jsonResponse(200, tokens())],
    });
    render(<Protected />);

    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't restore your session");
    await userEvent.setup().click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByText("secret dashboard")).toBeInTheDocument();
    expect(navigation.replace).not.toHaveBeenCalled(); // never bounced to login
  });
});
