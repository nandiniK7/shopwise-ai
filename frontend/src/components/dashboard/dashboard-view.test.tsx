import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { startSession } from "@/lib/api/session";
import { list, page } from "@/test/fixtures";
import { jsonResponse, mockFetch, renderWithQuery, tokens, USER } from "@/test/utils";

import { DashboardView } from "./dashboard-view";

const USER_RESPONSE = {
  ...USER,
  created_at: "2026-11-23T10:00:00Z",
};

beforeEach(() => {
  startSession(tokens());
});

describe("DashboardView", () => {
  it("summarizes saved lists and shows recent list progress from the API", async () => {
    mockFetch({
      "GET /api/v1/auth/me": [jsonResponse(200, USER_RESPONSE)],
      "GET /api/v1/lists?limit=24&offset=0": [
        jsonResponse(
          200,
          page([
            list({ item_count: 3, completed_count: 1 }),
            list({
              id: "l2",
              name: "Weekend market",
              budget: null,
              item_count: 4,
              completed_count: 2,
            }),
          ]),
        ),
      ],
    });

    renderWithQuery(<DashboardView />);

    expect(
      await screen.findByRole("heading", { name: /Good (morning|afternoon|evening), Asha/ }),
    ).toBeInTheDocument();
    const overview = screen.getByLabelText("Shopping overview");
    expect(within(overview).getByText("4", { exact: true })).toBeInTheDocument();
    expect(within(overview).getAllByText("Across 2 lists")).toHaveLength(2);
    expect(screen.getByRole("link", { name: /Weekly groceries/ })).toHaveAttribute(
      "href",
      "/lists/1f9b8c2e-7a41-4a8e-9c3b-6c0d2f1a9e01",
    );
    expect(screen.getByRole("link", { name: /Weekend market/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /New shopping list/ })).toBeInTheDocument();
  });
});
