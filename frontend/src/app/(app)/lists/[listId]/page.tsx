import type { Metadata } from "next";
import { Suspense } from "react";

import { PageLoader } from "@/components/feedback/states";
import { ListEditorView } from "@/components/lists/list-editor-view";

export const metadata: Metadata = { title: "Shopping list" };

export default function ListPage() {
  return (
    // The list id is only known at request time (Cache Components: useParams suspends).
    <Suspense fallback={<PageLoader label="Loading the list…" />}>
      <ListEditorView />
    </Suspense>
  );
}
