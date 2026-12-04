import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { toast } from "sonner";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { startSession } from "@/lib/api/session";
import { LIST_ID, list, page } from "@/test/fixtures";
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

import { ListsView } from "./lists-view";

vi.mock("next/navigation", () => nextNavigationMock());
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }));

const LISTS = "GET /api/v1/lists?limit=24&offset=0";

beforeEach(() => {
  navigation.reset();
  startSession(tokens()); // signed in: no refresh call needed
});

function bodyOf(call: unknown[]) {
  return JSON.parse((call[1] as RequestInit).body as string);
}

describe("ListsView", () => {
  it("shows a loading skeleton, then the user's lists with budget and progress", async () => {
    mockFetch({
      [LISTS]: [
        jsonResponse(
          200,
          page([
            list({
              name: "Weekly groceries",
              budget: "2500.00",
              item_count: 4,
              completed_count: 1,
            }),
            list({ id: "l2", name: "Diwali", budget: null }),
          ]),
        ),
      ],
    });
    renderWithQuery(<ListsView />);

    expect(screen.getByLabelText("Loading your lists")).toHaveAttribute("aria-busy", "true");
    const weekly = await screen.findByRole("link", { name: "Weekly groceries" });
    expect(weekly).toHaveAttribute("href", `/lists/${LIST_ID}`);
    expect(screen.getByText("Budget ₹2,500.00")).toBeInTheDocument();
    expect(screen.getByText("1 of 4 purchased")).toBeInTheDocument();
    expect(screen.getByText("No budget set")).toBeInTheDocument();
  });

  it("shows an empty state that creates the first list", async () => {
    const fetchMock = mockFetch({
      [LISTS]: [jsonResponse(200, page([])), jsonResponse(200, page([list()]))],
      "POST /api/v1/lists": [jsonResponse(201, list())],
    });
    renderWithQuery(<ListsView />);
    const user = userEvent.setup();

    expect(await screen.findByText("No shopping lists yet")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "New list" }));
    const dialog = await screen.findByRole("dialog", { name: "New shopping list" });
    await user.type(within(dialog).getByLabelText("Name"), "Weekly groceries");
    await user.type(within(dialog).getByLabelText(/Budget/), "2500");
    await user.click(within(dialog).getByRole("button", { name: "Create list" }));

    await screen.findByRole("link", { name: "Weekly groceries" }); // list refetched
    expect(bodyOf(callsTo(fetchMock, "POST /api/v1/lists")[0])).toEqual({
      name: "Weekly groceries",
      budget: "2500",
    });
    expect(toast.success).toHaveBeenCalled();
  });

  it("validates the new-list form before sending", async () => {
    const fetchMock = mockFetch({ [LISTS]: [jsonResponse(200, page([]))] });
    renderWithQuery(<ListsView />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "New list" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/Budget/), "12.345");
    await user.click(within(dialog).getByRole("button", { name: "Create list" }));

    expect(await within(dialog).findByText("Give the list a name.")).toBeInTheDocument();
    expect(within(dialog).getByText(/Enter an amount like 2500/)).toBeInTheDocument();
    expect(callsTo(fetchMock, "POST /api/v1/lists")).toHaveLength(0);
  });

  it("renames a list and clears its budget", async () => {
    const fetchMock = mockFetch({
      [LISTS]: [
        jsonResponse(200, page([list()])),
        jsonResponse(200, page([list({ name: "Diwali", budget: null })])),
      ],
      [`PATCH /api/v1/lists/${LIST_ID}`]: [
        jsonResponse(200, list({ name: "Diwali", budget: null })),
      ],
    });
    renderWithQuery(<ListsView />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Actions for Weekly groceries" }));
    await user.click(await screen.findByRole("menuitem", { name: /Edit name or budget/ }));
    const dialog = await screen.findByRole("dialog", { name: "Edit list" });
    const name = within(dialog).getByLabelText("Name");
    expect(name).toHaveValue("Weekly groceries");
    await user.clear(name);
    await user.type(name, "Diwali");
    await user.clear(within(dialog).getByLabelText(/Budget/));
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));

    await screen.findByRole("link", { name: "Diwali" });
    expect(bodyOf(callsTo(fetchMock, `PATCH /api/v1/lists/${LIST_ID}`)[0])).toEqual({
      name: "Diwali",
      budget: null, // empty field = clear the budget
    });
  });

  it("asks for confirmation before deleting a list", async () => {
    const fetchMock = mockFetch({
      [LISTS]: [jsonResponse(200, page([list({ item_count: 3 })])), jsonResponse(200, page([]))],
      [`DELETE /api/v1/lists/${LIST_ID}`]: [new Response(null, { status: 204 })],
    });
    renderWithQuery(<ListsView />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Actions for Weekly groceries" }));
    await user.click(await screen.findByRole("menuitem", { name: /Delete list/ }));
    const confirm = await screen.findByRole("alertdialog");
    expect(confirm).toHaveTextContent("its 3 items");
    expect(callsTo(fetchMock, `DELETE /api/v1/lists/${LIST_ID}`)).toHaveLength(0);

    await user.click(within(confirm).getByRole("button", { name: "Delete list" }));
    expect(await screen.findByText("No shopping lists yet")).toBeInTheDocument();
    expect(callsTo(fetchMock, `DELETE /api/v1/lists/${LIST_ID}`)).toHaveLength(1);
  });

  it("shows an error state with retry when lists cannot be loaded", async () => {
    mockFetch({
      [LISTS]: [errorResponse(500, "internal_error"), jsonResponse(200, page([list()]))],
    });
    renderWithQuery(<ListsView />);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("We couldn't load your lists");
    await userEvent.setup().click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: "Weekly groceries" })).toBeInTheDocument();
  });
});
