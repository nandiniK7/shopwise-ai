import type { Metadata } from "next";
import { Suspense } from "react";

import { ProductSearchView } from "@/components/catalogue/product-search-view";
import { PageLoader } from "@/components/feedback/states";

export const metadata: Metadata = { title: "Products" };

export default function ProductsPage() {
  return (
    // Search parameters are request-time data (Cache Components: useSearchParams suspends).
    <Suspense fallback={<PageLoader label="Loading products…" />}>
      <ProductSearchView />
    </Suspense>
  );
}
