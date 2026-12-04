import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { toast } from "sonner";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getAccessToken, sessionStore, startSession } from "@/lib/api/session";
import {
  USER,
  callsTo,
  mockFetch,
  navigation,
  nextNavigationMock,
  renderWithQuery,
  tokens,
} from "@/test/utils";

import { UserMenu, initialsOf } from "./user-menu";

vi.mock("next/navigation", () => nextNavigationMock());
vi.mock("sonner", () => ({ toast: { success: vi.fn(), warning: vi.fn() } }));
vi.mock("next-themes", () => ({ useTheme: () => ({ theme: "system", setTheme: vi.fn() }) }));

const LOGOUT = "POST /api/v1/auth/logout";

beforeEach(() => navigation.reset());

async function logOutViaMenu() {
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: /Account menu/ }));
  await user.click(await screen.findByRole("menuitem", { name: "Log out" }));
}

describe("UserMenu", () => {
  it("logs out: revokes the session, clears cached data and goes to login", async () => {
    startSession(tokens("jwt"));
    const fetchMock = mockFetch({ [LOGOUT]: [new Response(null, { status: 204 })] });
    const { queryClient } = renderWithQuery(<UserMenu user={USER} />);
    queryClient.setQueryData(["auth", "me"], USER);

    await logOutViaMenu();

    await vi.waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("/login"));
    expect(callsTo(fetchMock, LOGOUT)).toHaveLength(1);
    expect((callsTo(fetchMock, LOGOUT)[0][1] as RequestInit).credentials).toBe("include");
    expect(getAccessToken()).toBeNull();
    expect(sessionStore.getSnapshot().status).toBe("unauthenticated");
    expect(queryClient.getQueryData(["auth", "me"])).toBeUndefined();
    expect(toast.success).toHaveBeenCalled();
  });

  it("still logs out locally when the server is unreachable, and says so", async () => {
    startSession(tokens("jwt"));
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    renderWithQuery(<UserMenu user={USER} />);

    await logOutViaMenu();

    await vi.waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("/login"));
    expect(getAccessToken()).toBeNull();
    expect(toast.warning).toHaveBeenCalled();
  });

  it("shows the user's name and email", async () => {
    renderWithQuery(<UserMenu user={USER} />);
    await userEvent.setup().click(screen.getByRole("button", { name: /Account menu/ }));
    expect(await screen.findByText(USER.email)).toBeInTheDocument();
  });
});

describe("initialsOf", () => {
  it.each([
    [{ display_name: "Asha Rao", email: "a@x.com" }, "AR"],
    [{ display_name: "Asha", email: "a@x.com" }, "AS"],
    [{ display_name: null, email: "ravi.kumar@x.com" }, "RK"],
  ])("%o → %s", (user, expected) => {
    expect(initialsOf(user)).toBe(expected);
  });
});
