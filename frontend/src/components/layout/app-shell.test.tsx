import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { navigation, nextNavigationMock } from "@/test/utils";

import { AppShell } from "./app-shell";

vi.mock("next/navigation", () => nextNavigationMock());
vi.mock("@/hooks/use-session", () => ({ useSession: () => ({ user: null }) }));

beforeEach(() => {
  navigation.reset();
  navigation.pathname = "/lists/example/compare";
});

describe("AppShell navigation", () => {
  it("keeps a labeled, active mobile destination for nested routes", async () => {
    render(
      <AppShell>
        <h1>Compare prices</h1>
      </AppShell>,
    );

    const mobileNavigation = await screen.findByRole("navigation", { name: "Mobile navigation" });
    const listsLink = within(mobileNavigation).getByRole("link", { name: "My lists" });

    expect(listsLink).toHaveAttribute("href", "/lists");
    expect(listsLink).toHaveAttribute("aria-current", "page");
    expect(within(mobileNavigation).getByText("Lists")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute("href", "#main");
  });
});
