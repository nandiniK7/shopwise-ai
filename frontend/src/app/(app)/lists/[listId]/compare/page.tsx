import type { Metadata } from "next";
import { Suspense } from "react";

import { ComparisonView } from "@/components/comparison/comparison-view";
import { PageLoader } from "@/components/feedback/states";

export const metadata: Metadata = { title: "Compare prices" };

export default function ComparePage() {
  return (
    // The list id is request-time data (Cache Components: useParams suspends).
    <Suspense fallback={<PageLoader label="Loading the comparison…" />}>
      <ComparisonView />
    </Suspense>
  );
}
