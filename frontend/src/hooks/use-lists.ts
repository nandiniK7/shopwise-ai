"use client";

import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import {
  addItem,
  addItemsBulk,
  createList,
  deleteItem,
  deleteList,
  fetchList,
  fetchLists,
  parseText,
  updateItem,
  updateList,
} from "@/lib/api/lists";
import { queryKeys } from "@/lib/api/query-keys";
import type {
  BulkItem,
  ItemCreate,
  ItemUpdate,
  ListCreate,
  ListUpdate,
  ShoppingListDetail,
} from "@/lib/api/types";

// ------------------------------------------------------------------ queries
export function useLists(offset = 0) {
  return useQuery({
    queryKey: queryKeys.listsPage(offset),
    queryFn: ({ signal }) => fetchLists(offset, undefined, signal),
    placeholderData: (previous) => previous, // keep the old page visible while paging
  });
}

export function useList(listId: string) {
  return useQuery({
    queryKey: queryKeys.list(listId),
    queryFn: ({ signal }) => fetchList(listId, signal),
  });
}

/**
 * Lists and list summaries (counts, order) change whenever items change.
 * ["lists"] is a prefix of every list query (pages and details), so one
 * invalidation refreshes them all; a second call would cancel and restart the
 * same fetch.
 */
function refreshLists(queryClient: QueryClient) {
  void queryClient.invalidateQueries({ queryKey: queryKeys.lists });
}

// ------------------------------------------------------------------ lists
export function useCreateList() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ListCreate) => createList(body),
    onSuccess: () => refreshLists(queryClient),
  });
}

export function useUpdateList(listId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ListUpdate) => updateList(listId, body),
    onSuccess: () => refreshLists(queryClient),
  });
}

export function useDeleteList() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (listId: string) => deleteList(listId),
    onSuccess: (_data, listId) => {
      queryClient.removeQueries({ queryKey: queryKeys.list(listId) });
      refreshLists(queryClient);
    },
  });
}

// ------------------------------------------------------------------ items
export function useAddItem(listId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ItemCreate) => addItem(listId, body),
    onSuccess: () => refreshLists(queryClient),
  });
}

export function useAddItemsBulk(listId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (items: BulkItem[]) => addItemsBulk(listId, { source: "text", items }),
    onSuccess: () => refreshLists(queryClient),
  });
}

type Snapshot = { previous: ShoppingListDetail | undefined };

/**
 * Optimistic edits: the list on screen changes immediately and is rolled back if
 * the server refuses. The server's answer then replaces the guess.
 */
function useOptimisticItemMutation<TVariables>(
  listId: string,
  mutationFn: (variables: TVariables) => Promise<unknown>,
  apply: (detail: ShoppingListDetail, variables: TVariables) => ShoppingListDetail,
) {
  const queryClient = useQueryClient();
  const key = queryKeys.list(listId);
  return useMutation<unknown, Error, TVariables, Snapshot>({
    mutationFn,
    onMutate: async (variables) => {
      await queryClient.cancelQueries({ queryKey: key });
      const previous = queryClient.getQueryData<ShoppingListDetail>(key);
      if (previous) queryClient.setQueryData(key, apply(previous, variables));
      return { previous };
    },
    onError: (_error, _variables, context) => {
      if (context?.previous) queryClient.setQueryData(key, context.previous);
    },
    onSettled: () => refreshLists(queryClient),
  });
}

function withCounts(detail: ShoppingListDetail, items: ShoppingListDetail["items"]) {
  return {
    ...detail,
    items,
    item_count: items.length,
    completed_count: items.filter((item) => item.is_completed).length,
  };
}

export function useUpdateItem(listId: string) {
  return useOptimisticItemMutation(
    listId,
    ({ itemId, body }: { itemId: string; body: ItemUpdate }) => updateItem(itemId, body),
    (detail, { itemId, body }) => {
      let items = detail.items.map((item) =>
        item.id === itemId && body.is_completed != null
          ? { ...item, is_completed: body.is_completed }
          : item,
      );
      if (body.position != null) {
        const moving = items.find((item) => item.id === itemId);
        if (moving) {
          items = items.filter((item) => item.id !== itemId);
          items.splice(Math.min(body.position, items.length), 0, moving);
          items = items.map((item, position) => ({ ...item, position }));
        }
      }
      return withCounts(detail, items);
    },
  );
}

export function useDeleteItem(listId: string) {
  return useOptimisticItemMutation(
    listId,
    (itemId: string) => deleteItem(itemId),
    (detail, itemId) =>
      withCounts(
        detail,
        detail.items.filter((item) => item.id !== itemId),
      ),
  );
}

// ------------------------------------------------------------------ parsing
export function useParseText() {
  return useMutation({ mutationFn: (text: string) => parseText(text) });
}
