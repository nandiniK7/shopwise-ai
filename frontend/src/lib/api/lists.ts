/** /api/v1 lists, items and parsing endpoints (docs/api-specification.md §4-6). */
import { apiFetch } from "./client";
import type {
  BulkCreate,
  ItemCreate,
  ItemUpdate,
  ListCreate,
  ListUpdate,
  Page,
  ParseResponse,
  ShoppingList,
  ShoppingListDetail,
  ShoppingListItem,
} from "./types";

export const LISTS_PAGE_SIZE = 24;

export function fetchLists(offset = 0, limit = LISTS_PAGE_SIZE, signal?: AbortSignal) {
  return apiFetch<Page<ShoppingList>>(`/lists?limit=${limit}&offset=${offset}`, { signal });
}

export function fetchList(listId: string, signal?: AbortSignal) {
  return apiFetch<ShoppingListDetail>(`/lists/${encodeURIComponent(listId)}`, { signal });
}

export function createList(body: ListCreate) {
  return apiFetch<ShoppingList>("/lists", { method: "POST", body });
}

export function updateList(listId: string, body: ListUpdate) {
  return apiFetch<ShoppingList>(`/lists/${encodeURIComponent(listId)}`, {
    method: "PATCH",
    body,
  });
}

export function deleteList(listId: string) {
  return apiFetch<void>(`/lists/${encodeURIComponent(listId)}`, { method: "DELETE" });
}

export function addItem(listId: string, body: ItemCreate) {
  return apiFetch<ShoppingListItem>(`/lists/${encodeURIComponent(listId)}/items`, {
    method: "POST",
    body,
  });
}

/** Save items the user has reviewed and confirmed (all or nothing). */
export function addItemsBulk(listId: string, body: BulkCreate) {
  return apiFetch<{ items: ShoppingListItem[] }>(
    `/lists/${encodeURIComponent(listId)}/items/bulk`,
    { method: "POST", body },
  );
}

export function updateItem(itemId: string, body: ItemUpdate) {
  return apiFetch<ShoppingListItem>(`/items/${encodeURIComponent(itemId)}`, {
    method: "PATCH",
    body,
  });
}

export function deleteItem(itemId: string) {
  return apiFetch<void>(`/items/${encodeURIComponent(itemId)}`, { method: "DELETE" });
}

/** Suggestions only: the server saves nothing. */
export function parseText(text: string) {
  return apiFetch<ParseResponse>("/parse", { method: "POST", body: { text } });
}
