import type { Metadata } from "next";

import { ScansView } from "@/components/ocr/scans-view";

export const metadata: Metadata = { title: "My scans" };

export default function ScansPage() {
  return <ScansView />;
}
