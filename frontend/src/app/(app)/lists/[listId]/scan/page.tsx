import type { Metadata } from "next";
import { Suspense } from "react";

import { PageLoader } from "@/components/feedback/states";
import { ScanView } from "@/components/ocr/scan-view";

export const metadata: Metadata = { title: "Scan a list" };

export default function ScanPage() {
  return (
    // The list id and ?extraction= are request-time data (Cache Components).
    <Suspense fallback={<PageLoader />}>
      <ScanView />
    </Suspense>
  );
}
