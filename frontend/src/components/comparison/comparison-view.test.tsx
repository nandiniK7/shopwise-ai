import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { startSession } from "@/lib/api/session";
import { attaItem, basket, budget, comparison, unmatchedItem } from "@/test/comparison-fixtures";
import { LIST_ID, detail } from "@/test/fixtures";
import {
  callsTo,
  errorResponse,
  jsonResponse,
  mockFetch,
  navigation,
  renderWithQuery,
  tokens,
} from "@/test/utils";

import { ComparisonView } from "./comparison-view";

vi.mock("next/navigation", async () => (await import("@/test/utils")).nextNavigationMock());
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }));

const COMPARE = `GET /api/v1/lists/${LIST_ID}/comparison`;
const DETAIL = `GET /api/v1/lists/${LIST_ID}`;
const BUDGET = `PUT /api/v1/lists/${LIST_ID}/budget`;

function bodyOf(call: unknown[]) {
  return JSON.parse((call[1] as RequestInit).body as string);
}

function routes(data = comparison(), extra: Record<string, Response[]> = {}) {
  return {
    [DETAIL]: [jsonResponse(200, detail([]))],
    [COMPARE]: [jsonResponse(200, data), jsonResponse(200, data), jsonResponse(200, data)],
    ...extra,
  };
}

beforeEach(() => {
  navigation.reset();
  navigation.params = { listId: LIST_ID };
  startSession(tokens());
});

describe("ComparisonView", () => {
  it("shows a loading skeleton, then the overview with demo-labelled totals", async () => {
    mockFetch(routes());
    renderWithQuery(<ComparisonView />);
    expect(screen.getByLabelText("Loading the comparison")).toBeInTheDocument();

    const overview = await screen.findByRole("region", { name: "Overview" });
    expect(within(overview).getByText("Your plan")).toBeInTheDocument();
    expect(within(overview).getByText("SampleBazaar (demo)")).toBeInTheDocument();
    expect(within(overview).getAllByText("Demo price").length).toBeGreaterThanOrEqual(3);
    // Shown at the top of the page (and again under the cheapest combination).
    expect(screen.getAllByText(/Delivery fees and retailer checkout conditions/)[0]).toBeVisible();
    expect(screen.getByText(/the shops are fictional/i)).toBeInTheDocument();
  });

  it("shows packs, purchased and surplus quantities, unit and total price for the chosen offer", async () => {
    mockFetch(routes());
    renderWithQuery(<ComparisonView />);
    const items = await screen.findByRole("list", { name: "Item comparisons" });
    const card = within(items).getAllByRole("listitem")[0]!; // the card (its notes are nested)
    expect(within(card).getByText("Cheapest valid offer:")).toBeInTheDocument();
    const facts = (label: string) => within(card).getByText(label).nextElementSibling!;
    expect(facts("Packs needed")).toHaveTextContent("2");
    expect(facts("You get")).toHaveTextContent("10 kg");
    expect(facts("Left over")).toHaveTextContent("3 kg");
    expect(facts("Unit price")).toHaveTextContent("₹50.00 / kg");
    expect(facts("Pack price")).toHaveTextContent("₹250.00");
    expect(facts("Total")).toHaveTextContent("₹500.00");
    expect(facts("Total")).toHaveTextContent("Demo price");
    expect(within(card).getByText(/lowest unit price and the lowest total cost/)).toBeVisible();
  });

  it("lists every offer in the API's ranking, with cheapest-total and lowest-unit badges", async () => {
    mockFetch(routes());
    renderWithQuery(<ComparisonView />);
    await userEvent.click(
      await screen.findByRole("button", { name: "View alternatives for atta" }),
    );
    const table = screen.getByRole("table", { name: /All offers for atta/ });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getAllByRole("rowheader")[0]!.textContent)).toEqual([
      expect.stringContaining("SampleBazaar"),
      expect.stringContaining("DemoMart"),
      expect.stringContaining("QuickCart"),
      expect.stringContaining("DemoMart"),
    ]);
    expect(within(rows[0]!).getByText("Cheapest total")).toBeInTheDocument();
    expect(within(rows[2]!).getByText("Lowest unit price")).toBeInTheDocument();
    expect(within(rows[3]!).getByText("Out of stock")).toBeInTheDocument();
    expect(within(rows[3]!).queryByRole("button", { name: /Choose/ })).toBeNull();
    for (const row of rows)
      expect(within(row).getAllByText("Demo price").length).toBeGreaterThan(0);
  });

  it("saves an explicit choice of offer", async () => {
    const fetchMock = mockFetch(
      routes(comparison(), { "PATCH /api/v1/items/a1": [jsonResponse(200, {})] }),
    );
    renderWithQuery(<ComparisonView />);
    await userEvent.click(
      await screen.findByRole("button", { name: "View alternatives for atta" }),
    );
    await userEvent.click(
      screen.getByRole("button", {
        name: "Choose QuickCart Demo (demo) Aashirvaad Shudh Chakki Atta 25 kg for atta",
      }),
    );
    const [patch] = callsTo(fetchMock, "PATCH /api/v1/items/a1");
    expect(bodyOf(patch!)).toEqual({ selected_offer_id: "o-unit" });
  });

  it("never overrides a user's pricier choice: offers to switch, or to keep it", async () => {
    const chosen = attaItem({
      selected_offer_id: "o-big",
      chosen_offer_id: "o-big",
      chosen_by: "user_selection",
      saving_available: "20.00",
      options: attaItem().options.map((o) => ({
        ...o,
        is_chosen: o.offer_id === "o-big",
        is_selected: o.offer_id === "o-big",
      })),
    });
    const fetchMock = mockFetch(
      routes(comparison({ items: [chosen], possible_savings: "20.00" }), {
        "PATCH /api/v1/items/a1": [jsonResponse(200, {})],
      }),
    );
    renderWithQuery(<ComparisonView />);
    expect(await screen.findByText("Your selection:")).toBeInTheDocument();
    expect(screen.getByText(/would save/)).toHaveTextContent("₹20.00");

    await userEvent.click(screen.getByRole("button", { name: "Keep current selection" }));
    expect(screen.queryByRole("button", { name: /Use cheapest offer/ })).toBeNull();
    expect(callsTo(fetchMock, "PATCH /api/v1/items/a1")).toHaveLength(0);
  });

  it("switches to the cheapest offer only when asked", async () => {
    const chosen = attaItem({
      selected_offer_id: "o-big",
      chosen_offer_id: "o-big",
      chosen_by: "user_selection",
      saving_available: "20.00",
      options: attaItem().options.map((o) => ({
        ...o,
        is_chosen: o.offer_id === "o-big",
        is_selected: o.offer_id === "o-big",
      })),
    });
    const fetchMock = mockFetch(
      routes(comparison({ items: [chosen] }), {
        "PATCH /api/v1/items/a1": [jsonResponse(200, {})],
      }),
    );
    renderWithQuery(<ComparisonView />);
    await userEvent.click(
      await screen.findByRole("button", { name: "Use cheapest offer (save ₹20.00)" }),
    );
    const [patch] = callsTo(fetchMock, "PATCH /api/v1/items/a1");
    expect(bodyOf(patch!)).toEqual({ selected_offer_id: "o-cheap" });
  });

  it("labels complete, partial and unavailable single-shop baskets", async () => {
    mockFetch(routes());
    renderWithQuery(<ComparisonView />);
    const demomart = await screen.findByRole("listitem", { name: "DemoMart (demo) basket" });
    expect(within(demomart).getByText("Partial basket")).toBeInTheDocument();
    expect(within(demomart).getByText(/out of stock/)).toBeInTheDocument();
    expect(within(demomart).getByText("Total for available items only")).toBeInTheDocument();
    const quickcart = screen.getByRole("listitem", { name: "QuickCart Demo (demo) basket" });
    expect(within(quickcart).getByText("Unavailable")).toBeInTheDocument();
    const sample = screen.getByRole("listitem", { name: "SampleBazaar (demo) basket" });
    expect(within(sample).getByText("Complete basket")).toBeInTheDocument();
    expect(within(sample).getByText("Cheapest complete basket")).toBeInTheDocument();
  });

  it("shows the cheapest combination with its savings and checkout caveat", async () => {
    const mixed = basket({
      provider: null,
      providers: ["demomart", "samplebazaar"],
      total: "480.00",
    });
    mockFetch(routes(comparison({ mixed_basket: mixed, mixed_savings: "20.00" })));
    renderWithQuery(<ComparisonView />);
    const section = await screen.findByRole("region", { name: "Cheapest combination" });
    expect(within(section).getByText(/several separate checkouts/)).toBeVisible();
    expect(within(section).getByText("₹20.00")).toBeInTheDocument();
    expect(within(section).getByText(/vs the cheapest single shop \(SampleBazaar/)).toBeVisible();
    expect(within(section).getByText(/Delivery fees/)).toBeVisible();
  });

  it("warns about an incomplete estimate and never calls it within budget", async () => {
    const data = comparison({
      items: [attaItem(), unmatchedItem()],
      unresolved_count: 1,
      cheapest_complete_provider: null,
      mixed_savings: null,
      budget: budget({
        status: "incomplete",
        is_complete: false,
        unresolved: [{ item_id: "u1", item_name: "unicorn dust", reason: "not_matched" }],
      }),
    });
    mockFetch(routes(data));
    renderWithQuery(<ComparisonView />);
    const panel = await screen.findByRole("region", { name: "Budget" });
    expect(within(panel).getByText("Incomplete estimate")).toBeInTheDocument();
    expect(within(panel).queryByText("Within budget")).toBeNull();
    expect(within(panel).getByText(/at least/)).toBeInTheDocument();
    expect(within(panel).getByRole("progressbar")).toHaveAccessibleName(
      "At least 50.0% of budget used (estimate incomplete)",
    );
    expect(within(panel).getByText(/no matching product yet/)).toBeInTheDocument();
    expect(screen.getByText("No shop has every item")).toBeInTheDocument();
  });

  it.each([
    ["within_budget", "Within budget", "₹500.00 remaining"],
    ["near_budget", "Near budget", "₹500.00 remaining"],
  ] as const)("shows the %s state", async (status, label, text) => {
    mockFetch(routes(comparison({ budget: budget({ status }) })));
    renderWithQuery(<ComparisonView />);
    const panel = await screen.findByRole("region", { name: "Budget" });
    expect(within(panel).getByText(label)).toBeInTheDocument();
    expect(within(panel).getByText(new RegExp(text))).toBeInTheDocument();
    expect(within(panel).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "50");
  });

  it("shows the over-budget amount", async () => {
    mockFetch(
      routes(
        comparison({
          budget: budget({
            budget: "400.00",
            remaining: "-100.00",
            over_budget_amount: "100.00",
            utilization_percent: "125.0",
            status: "over_budget",
          }),
        }),
      ),
    );
    renderWithQuery(<ComparisonView />);
    const panel = await screen.findByRole("region", { name: "Budget" });
    expect(within(panel).getByText("Over budget")).toBeInTheDocument();
    expect(within(panel).getByText(/₹100.00 over budget/)).toBeInTheDocument();
    expect(within(panel).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100");
  });

  it("sets a budget, validating the amount first", async () => {
    const fetchMock = mockFetch(
      routes(comparison({ budget: budget({ budget: null, status: "no_budget" }) }), {
        [BUDGET]: [jsonResponse(200, budget({ budget: "750.00" }))],
      }),
    );
    renderWithQuery(<ComparisonView />);
    const input = await screen.findByLabelText("Budget (₹)");
    await userEvent.type(input, "12.345");
    await userEvent.click(screen.getByRole("button", { name: "Save budget" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter an amount in rupees");
    expect(callsTo(fetchMock, BUDGET)).toHaveLength(0);

    await userEvent.clear(input);
    await userEvent.type(input, "750");
    await userEvent.click(screen.getByRole("button", { name: "Save budget" }));
    const [put] = callsTo(fetchMock, BUDGET);
    expect(bodyOf(put!)).toEqual({ budget: "750" });
  });

  it("offers a retry when the comparison fails", async () => {
    mockFetch({
      [DETAIL]: [jsonResponse(200, detail([]))],
      [COMPARE]: [
        errorResponse(500, "internal_error", "Something went wrong."),
        jsonResponse(200, comparison()),
      ],
    });
    renderWithQuery(<ComparisonView />);
    expect(await screen.findByText("We couldn't compare prices")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Try again/ }));
    expect(await screen.findByRole("region", { name: "Overview" })).toBeInTheDocument();
  });

  it("explains an empty list", async () => {
    mockFetch(routes(comparison({ items: [], items_compared: 0 })));
    renderWithQuery(<ComparisonView />);
    expect(await screen.findByText("Nothing to compare yet")).toBeInTheDocument();
  });

  it("keeps wide tables scrollable inside their card on small screens", async () => {
    mockFetch(routes());
    renderWithQuery(<ComparisonView />);
    await userEvent.click(
      await screen.findByRole("button", { name: "View alternatives for atta" }),
    );
    const table = screen.getByRole("table", { name: /All offers for atta/ });
    expect(table.parentElement).toHaveClass("overflow-x-auto");
  });

  it("can include alternatives", async () => {
    const fetchMock = mockFetch({
      ...routes(),
      [`${COMPARE}?include_alternatives=true`]: [
        jsonResponse(200, comparison({ include_alternatives: true })),
      ],
    });
    renderWithQuery(<ComparisonView />);
    await userEvent.click(
      await screen.findByRole("checkbox", { name: "Include alternative products" }),
    );
    await vi.waitFor(() =>
      expect(callsTo(fetchMock, `${COMPARE}?include_alternatives=true`)).toHaveLength(1),
    );
  });
});
