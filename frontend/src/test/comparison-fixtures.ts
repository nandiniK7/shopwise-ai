/** Comparison/budget API payloads for tests (shapes match the generated types). */
import type {
  Basket,
  Budget,
  ComparisonOption,
  ItemComparison,
  ListComparison,
} from "@/lib/api/types";

import { LIST_ID } from "./fixtures";

const NOTICE =
  "Estimated product cost only. Delivery fees and retailer checkout conditions are not included. Prices are illustrative demo data.";

export function option(overrides: Partial<ComparisonOption> = {}): ComparisonOption {
  return {
    offer_id: "o-cheap",
    product_id: "p-atta-1",
    product_name: "Aashirvaad Shudh Chakki Atta",
    package_label: "5 kg",
    provider: { code: "samplebazaar", display_name: "SampleBazaar (demo)" },
    match_type: "exact",
    status: "valid",
    eligible: true,
    availability: "in_stock",
    price: "250.00",
    currency: "INR",
    unit_price: "50.00",
    unit_price_basis: "per_kg",
    packs: 2,
    purchased_quantity: "10 kg",
    surplus_quantity: "3 kg",
    line_cost: "500.00",
    cost_per_required_unit: "71.43",
    is_cheapest: true,
    is_lowest_unit_price: false,
    is_selected: false,
    is_chosen: true,
    reasons: ["2 packs needed (packs cannot be split)."],
    data_source: "seed",
    ...overrides,
  };
}

/** atta 7 kg: cheapest total (2 × 5 kg) vs lowest unit price (10 kg) vs out of stock. */
export function attaItem(overrides: Partial<ItemComparison> = {}): ItemComparison {
  return {
    item_id: "a1",
    name: "atta",
    brand: "Aashirvaad",
    raw_text: "Aashirvaad atta 7kg",
    requested: {
      quantity: "7",
      unit: "kg",
      unit_dimension: "mass",
      base_quantity: "7000",
      label: "7 kg",
    },
    status: "priced",
    options: [
      option(),
      option({
        offer_id: "o-big",
        product_id: "p-atta-10",
        package_label: "10 kg",
        provider: { code: "demomart", display_name: "DemoMart (demo)" },
        price: "520.00",
        unit_price: "52.00",
        packs: 1,
        purchased_quantity: "10 kg",
        line_cost: "520.00",
        is_cheapest: false,
        is_lowest_unit_price: false,
        is_chosen: false,
      }),
      option({
        offer_id: "o-unit",
        product_id: "p-atta-25",
        package_label: "25 kg",
        provider: { code: "quickcartdemo", display_name: "QuickCart Demo (demo)" },
        price: "1100.00",
        unit_price: "44.00",
        packs: 1,
        purchased_quantity: "25 kg",
        surplus_quantity: "18 kg",
        line_cost: "1100.00",
        is_cheapest: false,
        is_lowest_unit_price: true,
        is_chosen: false,
      }),
      option({
        offer_id: "o-oos",
        status: "out_of_stock",
        eligible: false,
        availability: "out_of_stock",
        price: "200.00",
        line_cost: "400.00",
        is_cheapest: false,
        is_chosen: false,
        provider: { code: "demomart", display_name: "DemoMart (demo)" },
        reasons: ["Out of stock at this demo shop."],
      }),
    ],
    cheapest_offer_id: "o-cheap",
    lowest_unit_price_offer_id: "o-unit",
    selected_offer_id: null,
    chosen_offer_id: "o-cheap",
    chosen_by: "cheapest",
    chosen_line_cost: "500.00",
    saving_available: "0.00",
    notes: [
      "The lowest unit price and the lowest total cost are different offers (a bigger pack can be cheaper per unit but cost more now).",
    ],
    contains_demo_prices: true,
    ...overrides,
  };
}

export function unmatchedItem(): ItemComparison {
  return {
    item_id: "u1",
    name: "unicorn dust",
    brand: null,
    raw_text: "unicorn dust 1kg",
    requested: {
      quantity: "1",
      unit: "kg",
      unit_dimension: "mass",
      base_quantity: "1000",
      label: "1 kg",
    },
    status: "not_matched",
    options: [],
    cheapest_offer_id: null,
    lowest_unit_price_offer_id: null,
    selected_offer_id: null,
    chosen_offer_id: null,
    chosen_by: null,
    chosen_line_cost: null,
    saving_available: null,
    notes: [],
    contains_demo_prices: false,
  };
}

function line(code: string, name: string, cost: string) {
  return {
    item_id: "a1",
    item_name: "atta",
    offer_id: `o-${code}`,
    product_name: "Aashirvaad Shudh Chakki Atta",
    package_label: "5 kg",
    provider: { code, display_name: name },
    packs: 2,
    line_cost: cost,
    unit_price: "50.00",
    unit_price_basis: "per_kg" as const,
    surplus_quantity: "3 kg",
    data_source: "seed",
  };
}

export function basket(overrides: Partial<Basket> = {}): Basket {
  return {
    provider: { code: "samplebazaar", display_name: "SampleBazaar (demo)" },
    providers: ["samplebazaar"],
    status: "complete",
    total: "500.00",
    item_count: 1,
    available_count: 1,
    unavailable_count: 0,
    incompatible_count: 0,
    not_matched_count: 0,
    missing: [],
    lines: [line("samplebazaar", "SampleBazaar (demo)", "500.00")],
    ...overrides,
  };
}

export function budget(overrides: Partial<Budget> = {}): Budget {
  return {
    list_id: LIST_ID,
    currency: "INR",
    budget: "1000.00",
    estimated_total: "500.00",
    is_complete: true,
    remaining: "500.00",
    over_budget_amount: "0.00",
    utilization_percent: "50.0",
    status: "within_budget",
    unresolved: [],
    savings_vs_best_complete_basket: "0.00",
    contains_demo_prices: true,
    notice: NOTICE,
    ...overrides,
  };
}

export function comparison(overrides: Partial<ListComparison> = {}): ListComparison {
  return {
    list_id: LIST_ID,
    currency: "INR",
    include_alternatives: false,
    contains_demo_prices: true,
    notice: NOTICE,
    notes: [NOTICE],
    items_compared: 1,
    unresolved_count: 0,
    items: [attaItem()],
    provider_baskets: [
      basket({
        provider: { code: "demomart", display_name: "DemoMart (demo)" },
        providers: ["demomart"],
        status: "partial",
        total: "0.00",
        available_count: 0,
        unavailable_count: 1,
        missing: [{ item_id: "a1", item_name: "atta", reason: "out_of_stock" }],
        lines: [],
      }),
      basket({
        provider: { code: "quickcartdemo", display_name: "QuickCart Demo (demo)" },
        providers: ["quickcartdemo"],
        status: "unavailable",
        total: "0.00",
        available_count: 0,
        unavailable_count: 1,
        missing: [{ item_id: "a1", item_name: "atta", reason: "not_sold" }],
        lines: [],
      }),
      basket(),
    ],
    cheapest_complete_provider: "samplebazaar",
    mixed_basket: basket({ provider: null }),
    mixed_savings: "0.00",
    current_plan: basket({ provider: null }),
    possible_savings: "0.00",
    budget: budget(),
    ...overrides,
  };
}
