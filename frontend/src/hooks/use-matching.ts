"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { updateItem } from "@/lib/api/lists";
import { addManualMatch, fetchListMatches, matchList } from "@/lib/api/matching";
import { queryKeys } from "@/lib/api/query-keys";
import type { ItemMatches, ListMatches } from "@/lib/api/types";

/** Stored matches for every item (fetched only once something has been matched). */
export function useListMatches(listId: string, { enabled }: { enabled: boolean }) {
  return useQuery({
    queryKey: queryKeys.listMatches(listId),
    queryFn: ({ signal }) => fetchListMatches(listId, signal),
    enabled,
  });
}

/** Run rules-v1 for the whole list; the response becomes the cached matches. */
export function useMatchList(listId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => matchList(listId),
    onSuccess: (data) => {
      queryClient.setQueryData(queryKeys.listMatches(listId), data);
      // Items now carry matched_at (and a stale selection may have been dropped).
      void queryClient.invalidateQueries({ queryKey: queryKeys.list(listId) });
    },
  });
}

function replaceItemResult(data: ListMatches | undefined, result: ItemMatches) {
  if (!data) return data;
  const known = data.results.some((r) => r.item_id === result.item_id);
  return {
    ...data,
    results: known
      ? data.results.map((r) => (r.item_id === result.item_id ? result : r))
      : [...data.results, result],
  };
}

/** The user picked a product from catalogue search for this item. */
export function useManualMatch(listId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ itemId, productId }: { itemId: string; productId: string }) =>
      addManualMatch(itemId, productId),
    onSuccess: (result) => {
      queryClient.setQueryData<ListMatches>(queryKeys.listMatches(listId), (data) =>
        replaceItemResult(data, result),
      );
    },
  });
}

/** Choose (or clear, with null) the offer the user intends to buy for an item. */
export function useSelectOffer(listId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ itemId, offerId }: { itemId: string; offerId: string | null }) =>
      updateItem(itemId, { selected_offer_id: offerId }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: queryKeys.list(listId) }),
  });
}
