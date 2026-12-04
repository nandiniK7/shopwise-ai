/** /api/v1 matching endpoints (docs/api-specification.md §9). */
import { apiFetch } from "./client";
import type { ItemMatches, ListMatches } from "./types";

export function matchList(listId: string) {
  return apiFetch<ListMatches>(`/lists/${encodeURIComponent(listId)}/match`, {
    method: "POST",
    body: { include_alternatives: true },
  });
}

export function fetchListMatches(listId: string, signal?: AbortSignal) {
  return apiFetch<ListMatches>(`/lists/${encodeURIComponent(listId)}/matches`, { signal });
}

/** The user picked a product from the catalogue for this item. */
export function addManualMatch(itemId: string, productId: string) {
  return apiFetch<ItemMatches>(`/items/${encodeURIComponent(itemId)}/matches/manual`, {
    method: "POST",
    body: { product_id: productId },
  });
}
