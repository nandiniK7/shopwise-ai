"use client";

import { ErrorState } from "@/components/feedback/states";

/** Last-resort boundary for rendering errors; details stay out of the UI. */
export default function GlobalError({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="mx-auto w-full max-w-md flex-1 px-4 py-24">
      <ErrorState message="An unexpected error occurred while showing this page." onRetry={reset} />
    </main>
  );
}
