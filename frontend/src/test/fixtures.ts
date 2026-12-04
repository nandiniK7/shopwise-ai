import type { ShoppingList, ShoppingListDetail, ShoppingListItem } from "@/lib/api/types";

export const LIST_ID = "1f9b8c2e-7a41-4a8e-9c3b-6c0d2f1a9e01";
const NOW = "2026-11-23T10:00:00Z";

export function list(overrides: Partial<ShoppingList> = {}): ShoppingList {
  return {
    id: LIST_ID,
    name: "Weekly groceries",
    budget: "2500.00",
    currency: "INR",
    item_count: 0,
    completed_count: 0,
    created_at: NOW,
    updated_at: NOW,
    ...overrides,
  };
}

export function item(overrides: Partial<ShoppingListItem> = {}): ShoppingListItem {
  return {
    id: "a1",
    shopping_list_id: LIST_ID,
    raw_text: "atta",
    name: "atta",
    brand: null,
    quantity: null,
    unit: null,
    unit_dimension: null,
    base_quantity: null,
    position: 0,
    is_completed: false,
    source: "manual",
    ocr_extraction_id: null,
    selected_offer_id: null,
    selected_offer: null,
    matched_at: null,
    created_at: NOW,
    updated_at: NOW,
    ...overrides,
  };
}

export function detail(
  items: ShoppingListItem[],
  overrides: Partial<ShoppingList> = {},
): ShoppingListDetail {
  return {
    ...list({
      item_count: items.length,
      completed_count: items.filter((i) => i.is_completed).length,
      ...overrides,
    }),
    items,
  };
}

export function page(items: ShoppingList[]) {
  return { items, total: items.length, limit: 24, offset: 0 };
}
