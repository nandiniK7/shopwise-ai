"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { fetchListComparison, setBudget } from "@/lib/api/comparison";
import { updateItem } from "@/lib/api/lists";
import { queryKeys } from "@/lib/api/query-keys";

/**
 * The whole comparison (items, baskets, cheapest mix, plan, budget) in one request.
 * Its key sits under ["lists"], so every list/item/budget change refreshes it.
 */
export function useListComparison(listId: string, includeAlternatives: boolean) {
  return useQuery({
    queryKey: queryKeys.listComparison(listId, includeAlternatives),
    queryFn: ({ signal }) => fetchListComparison(listId, includeAlternatives, signal),
    placeholderData: keepPreviousData,
  });
}

function useRefreshLists() {
  const queryClient = useQueryClient();
  // One prefix invalidation: list detail, comparison, budget and matches.
  return () => void queryClient.invalidateQueries({ queryKey: queryKeys.lists });
}

export function useSetBudget(listId: string) {
  const refresh = useRefreshLists();
  return useMutation({
    mutationFn: (budget: string | null) => setBudget(listId, budget),
    onSuccess: refresh,
  });
}

/** An explicit user choice of offer for an item (persisted with PATCH /items/{id}). */
export function useChooseOffer() {
  const refresh = useRefreshLists();
  return useMutation({
    mutationFn: ({ itemId, offerId }: { itemId: string; offerId: string | null }) =>
      updateItem(itemId, { selected_offer_id: offerId }),
    onSuccess: refresh,
  });
}
