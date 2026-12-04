import type { Metadata } from "next";
import { Suspense } from "react";

import { ProductDetailView } from "@/components/catalogue/product-detail-view";
import { PageLoader } from "@/components/feedback/states";

export const metadata: Metadata = { title: "Product" };

export default function ProductPage() {
  return (
    <Suspense fallback={<PageLoader label="Loading the product…" />}>
      <ProductDetailView />
    </Suspense>
  );
}
