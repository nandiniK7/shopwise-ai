/** TanStack Query keys, in one place so invalidation stays consistent. */
export const queryKeys = {
  currentUser: ["auth", "me"] as const,
  lists: ["lists"] as const,
  listsPage: (offset: number) => ["lists", "page", offset] as const,
  list: (listId: string) => ["lists", "detail", listId] as const,
  extractions: ["ocr"] as const,
  extractionsPage: (offset: number, listId?: string) =>
    ["ocr", "page", offset, listId ?? "all"] as const,
  extraction: (id: string) => ["ocr", "detail", id] as const,
  // Under ["lists"]: any list/item change (which can clear matches server-side)
  // refreshes stored matches through the same prefix invalidation.
  listMatches: (listId: string) => ["lists", "matches", listId] as const,
  listComparison: (listId: string, includeAlternatives: boolean) =>
    ["lists", "comparison", listId, includeAlternatives] as const,
  budget: (listId: string) => ["lists", "budget", listId] as const,
  products: (params: Record<string, unknown>) => ["catalogue", "products", params] as const,
  product: (id: string) => ["catalogue", "product", id] as const,
  categories: ["catalogue", "categories"] as const,
  providers: ["catalogue", "providers"] as const,
};
