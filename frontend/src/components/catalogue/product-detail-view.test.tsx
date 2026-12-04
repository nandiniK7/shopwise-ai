import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { startSession } from "@/lib/api/session";
import { offer, productDetail } from "@/test/catalogue-fixtures";
import {
  errorResponse,
  jsonResponse,
  mockFetch,
  navigation,
  nextNavigationMock,
  renderWithQuery,
  tokens,
} from "@/test/utils";

import { ProductDetailView } from "./product-detail-view";

vi.mock("next/navigation", () => nextNavigationMock());

beforeEach(() => {
  navigation.reset();
  navigation.params = { productId: "p-atta-5" };
  startSession(tokens());
});

describe("ProductDetailView", () => {
  it("shows every shop's offer with its demo label, unit price and stock", async () => {
    mockFetch({
      "GET /api/v1/products/p-atta-5": [
        jsonResponse(
          200,
          productDetail([
            offer(),
            offer({
              id: "o-2",
              price: "250.00",
              unit_price: "50.00",
              availability: "out_of_stock",
              provider: {
                id: "pr-2",
                code: "demomart",
                display_name: "DemoMart (demo)",
                is_fictional: true,
              },
            }),
          ]),
        ),
      ],
    });
    renderWithQuery(<ProductDetailView />);

    expect(
      await screen.findByRole("heading", { level: 1, name: "Aashirvaad Shudh Chakki Atta" }),
    ).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Offers for Aashirvaad Shudh Chakki Atta" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(
      within(rows[0]!).getByRole("rowheader", { name: "QuickCart Demo (demo)" }),
    ).toBeVisible();
    expect(within(rows[0]!).getByText("₹234.00")).toBeInTheDocument();
    expect(within(rows[0]!).getByText("₹46.80 / kg")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("Out of stock")).toBeInTheDocument();
    for (const row of rows) expect(within(row).getByText("Demo price")).toBeInTheDocument();
  });

  it("explains a missing product", async () => {
    mockFetch({
      "GET /api/v1/products/p-atta-5": [errorResponse(404, "not_found", "Product not found.")],
    });
    renderWithQuery(<ProductDetailView />);
    expect(await screen.findByText("Product not found")).toBeInTheDocument();
  });
});
