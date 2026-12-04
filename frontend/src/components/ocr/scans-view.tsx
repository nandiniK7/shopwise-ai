"use client";

import { ChevronLeft, ChevronRight, ScanText } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useExtractions } from "@/hooks/use-ocr";
import { describeError } from "@/lib/api/errors";
import { OCR_PAGE_SIZE } from "@/lib/api/ocr";
import type { OcrExtractionSummary } from "@/lib/api/types";

const dateTime = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" });

export function StatusBadge({ status }: { status: string }) {
  return status === "succeeded" ? (
    <Badge variant="secondary">Read</Badge>
  ) : (
    <Badge variant="outline" className="border-destructive/40 text-destructive">
      Failed
    </Badge>
  );
}

function ScanRow({ scan }: { scan: OcrExtractionSummary }) {
  return (
    <li>
      <Link
        href={`/scans/${scan.id}`}
        className="flex flex-col gap-2 px-4 py-4 outline-none hover:bg-muted/50 focus-visible:ring-3 focus-visible:ring-ring/50 sm:flex-row sm:items-center sm:justify-between"
      >
        <span className="min-w-0 space-y-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="truncate font-medium">{scan.original_filename}</span>
            <StatusBadge status={scan.status} />
          </span>
          <span className="block truncate text-sm text-muted-foreground">
            {scan.status === "succeeded"
              ? scan.text_preview || "No text was found"
              : "The text couldn't be read"}
          </span>
        </span>
        <span className="shrink-0 text-sm text-muted-foreground sm:text-right">
          <time dateTime={scan.created_at} className="block">
            {dateTime.format(new Date(scan.created_at))}
          </time>
          <span className="block">
            {scan.shopping_list_name ? `List: ${scan.shopping_list_name}` : "Not linked to a list"}
          </span>
        </span>
      </Link>
    </li>
  );
}

/** "My scans": the signed-in user's OCR history (the API only returns their own). */
export function ScansView() {
  const [offset, setOffset] = useState(0);
  const { data, isPending, isError, error, refetch, isRefetching } = useExtractions(offset);

  return (
    <div className="space-y-8">
      <div className="space-y-1.5">
        <h1 className="text-3xl font-semibold">My scans</h1>
        <p className="text-muted-foreground">
          Every image you scanned, with the text it contained. Photos themselves are never kept.
        </p>
      </div>
      {isPending ? (
        <div aria-busy="true" aria-label="Loading your scans" className="space-y-2">
          {Array.from({ length: 4 }, (_, index) => (
            <Skeleton key={index} className="h-20 rounded-xl" />
          ))}
        </div>
      ) : isError ? (
        <ErrorState
          title="We couldn't load your scans"
          message={describeError(error)}
          onRetry={() => void refetch()}
          retrying={isRefetching}
        />
      ) : data.total === 0 ? (
        <EmptyState
          icon={ScanText}
          title="No scans yet"
          description="Open one of your lists and choose “Scan a list” to turn a photo into items."
          action={
            <Button asChild>
              <Link href="/lists">Go to my lists</Link>
            </Button>
          }
        />
      ) : (
        <>
          <ul className="divide-y rounded-xl border bg-card shadow-xs">
            {data.items.map((scan) => (
              <ScanRow key={scan.id} scan={scan} />
            ))}
          </ul>
          {data.total > OCR_PAGE_SIZE ? (
            <nav aria-label="Pagination" className="flex items-center justify-between gap-4">
              <p className="text-sm text-muted-foreground">
                {offset + 1}–{Math.min(offset + OCR_PAGE_SIZE, data.total)} of {data.total}
              </p>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - OCR_PAGE_SIZE))}
                >
                  <ChevronLeft aria-hidden /> Previous
                </Button>
                <Button
                  variant="outline"
                  disabled={offset + OCR_PAGE_SIZE >= data.total}
                  onClick={() => setOffset(offset + OCR_PAGE_SIZE)}
                >
                  Next <ChevronRight aria-hidden />
                </Button>
              </div>
            </nav>
          ) : null}
        </>
      )}
    </div>
  );
}
