"use client";

import { ArrowLeft, ListPlus, ScanText, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";

import { EmptyState, ErrorState, PageLoader } from "@/components/feedback/states";
import { ConfidenceBadge } from "@/components/lists/suggestion-review-table";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useLists } from "@/hooks/use-lists";
import { useExtraction } from "@/hooks/use-ocr";
import { ApiError, describeError } from "@/lib/api/errors";
import { formatQuantity } from "@/lib/format";

import { RawTextPanel, ReliabilityNotice } from "./extraction-review";
import { StatusBadge } from "./scans-view";

const dateTime = new Intl.DateTimeFormat("en-IN", { dateStyle: "long", timeStyle: "short" });

/** Choose which list to review a stored scan into. */
function ReviewIntoList({
  extractionId,
  defaultListId,
}: {
  extractionId: string;
  defaultListId: string | null;
}) {
  const router = useRouter();
  const lists = useLists();
  const [listId, setListId] = useState(defaultListId ?? "");
  const options = lists.data?.items ?? [];
  if (lists.isPending) return null;
  if (options.length === 0) {
    return (
      <Button asChild variant="outline">
        <Link href="/lists">Create a list first</Link>
      </Button>
    );
  }
  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
      <div className="space-y-1">
        <label htmlFor="review-list" className="text-sm font-medium">
          Add items to
        </label>
        <select
          id="review-list"
          value={listId}
          onChange={(event) => setListId(event.target.value)}
          className="h-9 w-full min-w-56 rounded-lg border border-input bg-transparent px-2 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30"
        >
          <option value="">Choose a list…</option>
          {options.map((list) => (
            <option key={list.id} value={list.id}>
              {list.name}
            </option>
          ))}
        </select>
      </div>
      <Button
        disabled={listId === ""}
        onClick={() => router.push(`/lists/${listId}/scan?extraction=${extractionId}`)}
      >
        <ListPlus data-icon="inline-start" aria-hidden />
        Review and add items
      </Button>
    </div>
  );
}

export function ScanDetailView() {
  const { extractionId } = useParams<{ extractionId: string }>();
  const {
    data: scan,
    isPending,
    isError,
    error,
    refetch,
    isRefetching,
  } = useExtraction(extractionId);

  if (isPending) return <PageLoader label="Loading the scan…" />;
  if (isError) {
    const missing = error instanceof ApiError && (error.status === 404 || error.status === 422);
    return missing ? (
      <EmptyState
        icon={ScanText}
        title="Scan not found"
        description="It may belong to another account, or the link is wrong."
        action={
          <Button asChild variant="outline">
            <Link href="/scans">Back to my scans</Link>
          </Button>
        }
      />
    ) : (
      <ErrorState
        title="We couldn't load this scan"
        message={describeError(error)}
        onRetry={() => void refetch()}
        retrying={isRefetching}
      />
    );
  }

  const suggestions = scan.parsed?.items ?? [];
  return (
    <div className="space-y-6">
      <Link
        href="/scans"
        className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <ArrowLeft className="size-4" aria-hidden /> My scans
      </Link>
      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-3xl font-semibold break-all">{scan.original_filename}</h1>
          <StatusBadge status={scan.status} />
        </div>
        <p className="text-sm text-muted-foreground">
          Scanned{" "}
          <time dateTime={scan.created_at}>{dateTime.format(new Date(scan.created_at))}</time> ·{" "}
          {scan.image.width} × {scan.image.height} px · read in{" "}
          {(scan.processing_ms / 1000).toFixed(1)} s with {scan.engine} {scan.engine_version}
        </p>
      </header>

      {scan.status === "failed" ? (
        <Alert variant="destructive">
          <TriangleAlert aria-hidden />
          <AlertDescription>
            The text couldn&apos;t be read
            {scan.error_code === "ocr_timeout" ? " in time (the image took too long)" : ""}. Try
            scanning a clearer photo.
          </AlertDescription>
        </Alert>
      ) : (
        <>
          <ReliabilityNotice text={scan.reliability_notice} />
          {scan.warnings.map((warning) => (
            <Alert key={warning.code} className="border-warning/40">
              <TriangleAlert aria-hidden className="text-warning" />
              <AlertDescription>{warning.message}</AlertDescription>
            </Alert>
          ))}
          <RawTextPanel extraction={scan} />
          <Card>
            <CardHeader>
              <CardTitle>Suggestions at the time of the scan ({suggestions.length})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-5">
              {suggestions.length > 0 ? (
                <ul className="divide-y rounded-lg border">
                  {suggestions.map((item, index) => (
                    <li
                      key={index}
                      className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm"
                    >
                      <span>
                        <span className="font-medium first-letter:uppercase">{item.name}</span>
                        {formatQuantity(item.quantity, item.unit) ? (
                          <span className="text-muted-foreground">
                            {" "}
                            · {formatQuantity(item.quantity, item.unit)}
                          </span>
                        ) : null}
                        {item.brand ? (
                          <span className="text-muted-foreground"> · {item.brand}</span>
                        ) : null}
                      </span>
                      <ConfidenceBadge value={item.ocr_confidence} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">No items were suggested.</p>
              )}
              <ReviewIntoList extractionId={scan.id} defaultListId={scan.shopping_list_id} />
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
