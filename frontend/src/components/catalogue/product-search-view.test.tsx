import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { startSession } from "@/lib/api/session";
import { product } from "@/test/catalogue-fixtures";
import {
  jsonResponse,
  mockFetch,
  navigation,
  nextNavigationMock,
  renderWithQuery,
  tokens,
} from "@/test/utils";

import { ProductSearchView, queryFromParams } from "./product-search-view";

vi.mock("next/navigation", () => nextNavigationMock());

const CATEGORIES = {
  items: [
    {
      id: "c-0",
      name: "Staples",
      slug: "staples",
      children: [{ id: "c-1", name: "Flours & Grains", slug: "flours-grains", children: [] }],
    },
  ],
};

function page(items: ReturnType<typeof product>[], total = items.length) {
  return { items, total, limit: 24, offset: 0, contains_demo_data: items.length > 0 };
}

beforeEach(() => {
  navigation.reset();
  navigation.pathname = "/products";
  startSession(tokens());
});

describe("ProductSearchView", () => {
  it("lists real API results, each price labelled as demo data", async () => {
    navigation.searchParams = new URLSearchParams("q=ashirvad ata");
    mockFetch({
      "GET /api/v1/categories": [jsonResponse(200, CATEGORIES)],
      "GET /api/v1/products?limit=24&q=ashirvad+ata": [
        jsonResponse(
          200,
          page([
            product(),
            product({ id: "p-2", package: { ...product().package, label: "10 kg" } }),
          ]),
        ),
      ],
    });
    renderWithQuery(<ProductSearchView />);

    const results = await screen.findByRole("region", { name: "Search results" });
    expect(within(results).getByText(/2 products for “ashirvad ata”/)).toBeInTheDocument();
    const cards = within(results).getAllByRole("listitem");
    expect(cards).toHaveLength(2);
    for (const card of cards) {
      expect(within(card).getByText("Demo price")).toBeInTheDocument();
      expect(within(card).getByText("₹46.80 / kg")).toBeInTheDocument();
    }
    expect(
      within(cards[0]!).getByRole("link", { name: "Aashirvaad Shudh Chakki Atta" }),
    ).toHaveAttribute("href", "/products/p-atta-5");
    expect(screen.getByText(/the shops are fictional/i)).toBeInTheDocument();
  });

  it("puts the search and filters in the URL", async () => {
    mockFetch({
      "GET /api/v1/categories": [jsonResponse(200, CATEGORIES)],
      "GET /api/v1/products?limit=24": [jsonResponse(200, page([product()]))],
    });
    renderWithQuery(<ProductSearchView />);
    await screen.findByRole("region", { name: "Search results" });

    await userEvent.type(screen.getByRole("searchbox", { name: "Search products" }), "toor dal");
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(navigation.replace).toHaveBeenLastCalledWith("/products?q=toor+dal", { scroll: false });

    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Sort" }), "price_asc");
    expect(navigation.replace).toHaveBeenLastCalledWith("/products?sort=price_asc", {
      scroll: false,
    });

    await userEvent.click(screen.getByRole("checkbox", { name: "In stock only" }));
    expect(navigation.replace).toHaveBeenLastCalledWith("/products?in_stock=true", {
      scroll: false,
    });
  });

  it("shows an empty state when nothing matches", async () => {
    navigation.searchParams = new URLSearchParams("q=zzz");
    mockFetch({
      "GET /api/v1/categories": [jsonResponse(200, CATEGORIES)],
      "GET /api/v1/products?limit=24&q=zzz": [jsonResponse(200, page([]))],
    });
    renderWithQuery(<ProductSearchView />);
    expect(await screen.findByText("No products found")).toBeInTheDocument();
  });
});

describe("queryFromParams", () => {
  it("keeps only valid values", () => {
    expect(
      queryFromParams(new URLSearchParams("q=milk&sort=bogus&offset=-5&in_stock=yes")),
    ).toEqual({
      q: "milk",
      category: undefined,
      sort: undefined,
      in_stock: undefined,
      offset: undefined,
    });
    expect(
      queryFromParams(new URLSearchParams("sort=unit_price_asc&offset=24&in_stock=true")),
    ).toMatchObject({
      sort: "unit_price_asc",
      offset: 24,
      in_stock: true,
    });
  });
});
