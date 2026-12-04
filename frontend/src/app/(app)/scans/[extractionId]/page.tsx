import type { Metadata } from "next";
import { Suspense } from "react";

import { PageLoader } from "@/components/feedback/states";
import { ScanDetailView } from "@/components/ocr/scan-detail-view";

export const metadata: Metadata = { title: "Scan" };

export default function ScanDetailPage() {
  return (
    <Suspense fallback={<PageLoader />}>
      <ScanDetailView />
    </Suspense>
  );
}
