"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import {
  fetchCategories,
  fetchProduct,
  fetchProviders,
  searchProducts,
  type ProductQuery,
} from "@/lib/api/catalogue";
import { queryKeys } from "@/lib/api/query-keys";

// Reference data changes only when the catalogue is re-seeded.
const REFERENCE_STALE_MS = 10 * 60 * 1000;

export function useProducts(query: ProductQuery, { enabled = true }: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: queryKeys.products({ ...query }),
    queryFn: ({ signal }) => searchProducts(query, signal),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useProduct(productId: string) {
  return useQuery({
    queryKey: queryKeys.product(productId),
    queryFn: ({ signal }) => fetchProduct(productId, signal),
  });
}

export function useCategories() {
  return useQuery({
    queryKey: queryKeys.categories,
    queryFn: ({ signal }) => fetchCategories(signal),
    staleTime: REFERENCE_STALE_MS,
  });
}

export function useProviders() {
  return useQuery({
    queryKey: queryKeys.providers,
    queryFn: ({ signal }) => fetchProviders(signal),
    staleTime: REFERENCE_STALE_MS,
  });
}
