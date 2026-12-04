/** Matching inside the list editor: find products, inspect, select, choose manually. */
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ListEditorView } from "@/components/lists/list-editor-view";
import { startSession } from "@/lib/api/session";
import {
  itemMatches,
  listMatches,
  match,
  offer,
  product,
  selectedOffer,
} from "@/test/catalogue-fixtures";
import { LIST_ID, detail, item } from "@/test/fixtures";
import {
  callsTo,
  errorResponse,
  jsonResponse,
  mockFetch,
  navigation,
  renderWithQuery,
  tokens,
} from "@/test/utils";

// Imported lazily: ListEditorView (imported above) loads next/navigation first.
vi.mock("next/navigation", async () => (await import("@/test/utils")).nextNavigationMock());
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }));

const DETAIL = `GET /api/v1/lists/${LIST_ID}`;
const MATCHES = `GET /api/v1/lists/${LIST_ID}/matches`;
const MATCH = `POST /api/v1/lists/${LIST_ID}/match`;

const ATTA = item({
  id: "a1",
  name: "atta",
  brand: "Aashirvaad",
  quantity: "5",
  unit: "kg",
  raw_text: "Aashirvad ata 5kg",
});
const MATCHED_ATTA = { ...ATTA, matched_at: "2026-11-24T00:00:00Z" };

function bodyOf(call: unknown[]) {
  return JSON.parse((call[1] as RequestInit).body as string);
}

beforeEach(() => {
  navigation.reset();
  navigation.params = { listId: LIST_ID };
  startSession(tokens());
});

describe("list matching", () => {
  it("does not ask for matches before anything was matched", async () => {
    const fetchMock = mockFetch({ [DETAIL]: [jsonResponse(200, detail([ATTA]))] });
    renderWithQuery(<ListEditorView />);
    expect(await screen.findByRole("button", { name: "Find products" })).toBeEnabled();
    expect(callsTo(fetchMock, MATCHES)).toHaveLength(0);
  });

  it("finds products for the list and shows the best match with a demo price", async () => {
    const fetchMock = mockFetch({
      [DETAIL]: [jsonResponse(200, detail([ATTA])), jsonResponse(200, detail([MATCHED_ATTA]))],
      [MATCH]: [jsonResponse(200, listMatches([itemMatches("a1")]))],
      [MATCHES]: [jsonResponse(200, listMatches([itemMatches("a1")]))],
    });
    renderWithQuery(<ListEditorView />);
    await userEvent.click(await screen.findByRole("button", { name: "Find products" }));

    expect(callsTo(fetchMock, MATCH)).toHaveLength(1);
    const row = (await screen.findByText("Best match:")).closest("li")!;
    expect(within(row).getByText("Aashirvaad Shudh Chakki Atta 5 kg")).toBeInTheDocument();
    expect(within(row).getByText("Demo price")).toBeInTheDocument();
    // The original line is still shown, unchanged.
    expect(within(row).getByText("“Aashirvad ata 5kg”")).toBeInTheDocument();
  });

  it("explains the match, lists alternatives and saves the chosen offer", async () => {
    const alternative = match({
      id: "m-2",
      match_type: "alternative",
      score: "0.7647",
      rank: 2,
      product: product({ id: "p-pills", name: "Pillsbury Chakki Fresh Atta" }),
      offers: [offer({ id: "o-9", product_id: "p-pills" })],
    });
    const fetchMock = mockFetch({
      [DETAIL]: [
        jsonResponse(200, detail([MATCHED_ATTA])),
        jsonResponse(
          200,
          detail([
            {
              ...MATCHED_ATTA,
              selected_offer_id: "o-2",
              selected_offer: selectedOffer({
                id: "o-2",
                provider_display_name: "DemoMart (demo)",
                price: "236.00",
                unit_price: "47.20",
              }),
            },
          ]),
        ),
      ],
      [MATCHES]: [
        jsonResponse(200, listMatches([itemMatches("a1", { alternatives: [alternative] })])),
        jsonResponse(200, listMatches([itemMatches("a1", { alternatives: [alternative] })])),
      ],
      "PATCH /api/v1/items/a1": [jsonResponse(200, { ...MATCHED_ATTA, selected_offer_id: "o-2" })],
    });
    renderWithQuery(<ListEditorView />);
    await userEvent.click(await screen.findByRole("button", { name: "Compare & choose for atta" }));

    const dialog = await screen.findByRole("dialog");
    const best = within(dialog).getByRole("region", { name: "Best matches" });
    const alternatives = within(dialog).getByRole("region", { name: "Alternatives" });
    expect(within(alternatives).getByText("Pillsbury Chakki Fresh Atta")).toBeInTheDocument();

    await userEvent.click(within(best).getByText("Why this match?"));
    const signals = within(best).getByRole("list", {
      name: "Match signals for Aashirvaad Shudh Chakki Atta",
    });
    expect(within(signals).getAllByRole("listitem")).toHaveLength(5);
    expect(within(signals).getByText(/Brand matches: Aashirvaad/)).toBeVisible();
    expect(within(signals).getByText(/Both measured by mass/)).toBeVisible();

    await userEvent.click(
      within(best).getByRole("button", { name: "Select DemoMart (demo) at 236.00" }),
    );
    const [patch] = callsTo(fetchMock, "PATCH /api/v1/items/a1");
    expect(bodyOf(patch!)).toEqual({ selected_offer_id: "o-2" });

    // After the refetch the row shows the saved selection.
    expect(await screen.findByText("Selected:")).toBeInTheDocument();
    const row = screen.getByText("Selected:").closest("li")!;
    expect(within(row).getByText(/at DemoMart \(demo\)/)).toBeInTheDocument();
    expect(within(row).getByText("₹236.00")).toBeInTheDocument();
    expect(within(row).getByText("Demo price")).toBeInTheDocument();
  });

  it("lets the user pick a product from the catalogue", async () => {
    const fetchMock = mockFetch({
      [DETAIL]: [jsonResponse(200, detail([MATCHED_ATTA]))],
      [MATCHES]: [
        jsonResponse(
          200,
          listMatches([
            itemMatches("a1", {
              status: "unmatched",
              exact: [],
              unmatched_reason: "below_threshold",
            }),
          ]),
        ),
      ],
      "GET /api/v1/products?limit=8&q=Aashirvaad+atta": [
        jsonResponse(200, {
          items: [product()],
          total: 1,
          limit: 8,
          offset: 0,
          contains_demo_data: true,
        }),
      ],
      "POST /api/v1/items/a1/matches/manual": [
        jsonResponse(
          200,
          itemMatches("a1", { exact: [], manual: [match({ id: "m-9", match_type: "manual" })] }),
        ),
      ],
    });
    renderWithQuery(<ListEditorView />);
    expect(await screen.findByText("No matching product found")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Search catalogue for atta" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/none closely enough/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Search" }));
    await userEvent.click(
      await within(dialog).findByRole("button", { name: "Use Aashirvaad Shudh Chakki Atta 5 kg" }),
    );
    const [manual] = callsTo(fetchMock, "POST /api/v1/items/a1/matches/manual");
    expect(bodyOf(manual!)).toEqual({ product_id: "p-atta-5" });
    expect(await within(dialog).findByRole("region", { name: "Your picks" })).toBeInTheDocument();
  });

  it("reports a refused selection", async () => {
    const { toast } = await import("sonner");
    mockFetch({
      [DETAIL]: [jsonResponse(200, detail([MATCHED_ATTA]))],
      [MATCHES]: [jsonResponse(200, listMatches([itemMatches("a1")]))],
      "PATCH /api/v1/items/a1": [
        errorResponse(422, "invalid_offer_selection", "That offer is not a match for this item."),
      ],
    });
    renderWithQuery(<ListEditorView />);
    await userEvent.click(await screen.findByRole("button", { name: "Compare & choose for atta" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(
      within(dialog).getAllByRole("button", { name: /^Select QuickCart Demo/ })[0]!,
    );
    await vi.waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith("That offer is not a match for this item."),
    );
  });
});
