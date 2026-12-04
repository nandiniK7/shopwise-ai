/** /api/v1 catalogue endpoints (docs/api-specification.md §8). Public demo data. */
import { apiFetch } from "./client";
import type { CategoryNode, ProductDetail, ProductPage, ProductSort, Provider } from "./types";

export const PRODUCTS_PAGE_SIZE = 24;

export interface ProductQuery {
  q?: string;
  category?: string;
  brand?: string[];
  provider?: string[];
  min_price?: string;
  max_price?: string;
  in_stock?: boolean;
  sort?: ProductSort;
  limit?: number;
  offset?: number;
}

/** Query string with only the parameters that are set (repeatable ones repeated). */
export function productQueryString(query: ProductQuery): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => params.append(key, String(v)));
    else params.set(key, String(value));
  }
  return params.toString();
}

export function searchProducts(query: ProductQuery, signal?: AbortSignal) {
  const qs = productQueryString({ limit: PRODUCTS_PAGE_SIZE, ...query });
  return apiFetch<ProductPage>(`/products?${qs}`, { signal });
}

export function fetchProduct(productId: string, signal?: AbortSignal) {
  return apiFetch<ProductDetail>(`/products/${encodeURIComponent(productId)}`, { signal });
}

export function fetchCategories(signal?: AbortSignal) {
  return apiFetch<{ items: CategoryNode[] }>("/categories", { signal });
}

export function fetchProviders(signal?: AbortSignal) {
  return apiFetch<{ items: Provider[] }>("/providers", { signal });
}
