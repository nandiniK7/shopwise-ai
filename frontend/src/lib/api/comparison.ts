/** /api/v1 comparison and budget endpoints (docs/api-specification.md §10). */
import { apiFetch } from "./client";
import type { Budget, ItemComparison, ListComparison } from "./types";

export function fetchListComparison(
  listId: string,
  includeAlternatives = false,
  signal?: AbortSignal,
) {
  const qs = includeAlternatives ? "?include_alternatives=true" : "";
  return apiFetch<ListComparison>(`/lists/${encodeURIComponent(listId)}/comparison${qs}`, {
    signal,
  });
}

export function fetchItemComparison(itemId: string, signal?: AbortSignal) {
  return apiFetch<ItemComparison>(`/items/${encodeURIComponent(itemId)}/comparison`, { signal });
}

export function fetchBudget(listId: string, signal?: AbortSignal) {
  return apiFetch<Budget>(`/lists/${encodeURIComponent(listId)}/budget`, { signal });
}

/** Set the budget (decimal string), or remove it with null. */
export function setBudget(listId: string, budget: string | null) {
  return apiFetch<Budget>(`/lists/${encodeURIComponent(listId)}/budget`, {
    method: "PUT",
    body: { budget },
  });
}
