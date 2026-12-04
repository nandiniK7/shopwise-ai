/** Catalogue/matching API payloads for tests (shapes match the generated types). */
import type {
  ItemMatches,
  ListMatches,
  Offer,
  Product,
  ProductDetail,
  ProductMatch,
  SelectedOffer,
} from "@/lib/api/types";

import { LIST_ID } from "./fixtures";

const NOW = "2026-11-24T00:00:00Z";

export function product(overrides: Partial<Product> = {}): Product {
  return {
    id: "p-atta-5",
    name: "Aashirvaad Shudh Chakki Atta",
    brand: { id: "b-1", name: "Aashirvaad" },
    category: { id: "c-1", name: "Flours & Grains", slug: "flours-grains" },
    variant: null,
    package: {
      quantity: "5",
      unit: "kg",
      pack_count: 1,
      unit_dimension: "mass",
      base_quantity: "5000",
      label: "5 kg",
    },
    data_source: "seed",
    lowest_price: {
      amount: "234.00",
      currency: "INR",
      unit_price: "46.80",
      unit_price_basis: "per_kg",
    },
    ...overrides,
  };
}

export function offer(overrides: Partial<Offer> = {}): Offer {
  return {
    id: "o-1",
    product_id: "p-atta-5",
    provider: {
      id: "pr-1",
      code: "quickcartdemo",
      display_name: "QuickCart Demo (demo)",
      is_fictional: true,
    },
    price: "234.00",
    mrp: "259.00",
    currency: "INR",
    unit_price: "46.80",
    unit_price_basis: "per_kg",
    unit_price_status: "ok",
    availability: "in_stock",
    product_url: null,
    data_source: "seed",
    fetched_at: NOW,
    ...overrides,
  };
}

export function productDetail(offers: Offer[] = [offer()]): ProductDetail {
  return { ...product(), description: null, offers };
}

export function match(overrides: Partial<ProductMatch> = {}): ProductMatch {
  return {
    id: "m-1",
    match_type: "exact",
    score: "1.0000",
    rank: 1,
    algorithm_version: "rules-v1",
    product: product(),
    offers: [
      offer(),
      offer({
        id: "o-2",
        price: "236.00",
        unit_price: "47.20",
        provider: {
          id: "pr-2",
          code: "demomart",
          display_name: "DemoMart (demo)",
          is_fictional: true,
        },
      }),
    ],
    reasons: {
      algorithm_version: "rules-v1",
      signals: {
        name_similarity: {
          score: 1.0,
          weight: 0.4,
          explanation: "Name 'atta' is 1.00 similar to 'aashirvaad shudh chakki atta'",
        },
        brand: { score: 1.0, weight: 0.25, explanation: "Brand matches: Aashirvaad" },
        quantity: { score: 1.0, weight: 0.2, explanation: "Pack 5 kg equals requested 5 kg" },
        category: { score: 1.0, weight: 0.15, explanation: "Category: Flours & Grains" },
        unit_dimension: { result: "compatible", explanation: "Both measured by mass" },
      },
      classification_rule: "all_stated_requirements_met",
      unmet_requirements: [],
      summary: "Exact: same brand, same pack size, name closely matches.",
    },
    created_at: NOW,
    ...overrides,
  };
}

export function itemMatches(itemId: string, overrides: Partial<ItemMatches> = {}): ItemMatches {
  return {
    item_id: itemId,
    algorithm_version: "rules-v1",
    status: "matched",
    matched_at: NOW,
    exact: [match()],
    alternatives: [],
    manual: [],
    unmatched_reason: null,
    contains_demo_data: true,
    ...overrides,
  };
}

export function listMatches(results: ItemMatches[]): ListMatches {
  return {
    list_id: LIST_ID,
    algorithm_version: "rules-v1",
    results,
    contains_demo_data: true,
  };
}

export function selectedOffer(overrides: Partial<SelectedOffer> = {}): SelectedOffer {
  return {
    id: "o-1",
    product_id: "p-atta-5",
    product_name: "Aashirvaad Shudh Chakki Atta",
    package_label: "5 kg",
    provider_code: "quickcartdemo",
    provider_display_name: "QuickCart Demo (demo)",
    price: "234.00",
    currency: "INR",
    unit_price: "46.80",
    unit_price_basis: "per_kg",
    availability: "in_stock",
    data_source: "seed",
    ...overrides,
  };
}
