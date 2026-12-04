"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ChevronDown, FileText, ShieldAlert, TriangleAlert } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useFieldArray, useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";

import {
  ConfidenceBadge,
  DiscardedLines,
  SuggestionReviewTable,
  toReviewRow,
} from "@/components/lists/suggestion-review-table";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { useSaveOcrItems } from "@/hooks/use-ocr";
import { ApiError, describeError } from "@/lib/api/errors";
import type { OcrExtraction } from "@/lib/api/types";
import { reviewFormSchema, reviewedItems, type ReviewFormValues } from "@/lib/validation/lists";

/** The raw OCR output, exactly as stored: collapsed by default. */
export function RawTextPanel({ extraction }: { extraction: OcrExtraction }) {
  return (
    <details className="group rounded-xl border bg-card">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-xl px-4 py-3 text-sm font-medium outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
        <span className="flex items-center gap-2">
          <FileText className="size-4 text-muted-foreground" aria-hidden />
          Extracted text ({extraction.lines.length} line{extraction.lines.length === 1 ? "" : "s"})
          {extraction.mean_confidence !== null ? (
            <span className="font-normal text-muted-foreground">
              · average confidence {Math.round(extraction.mean_confidence)}%
            </span>
          ) : null}
        </span>
        <ChevronDown
          className="size-4 text-muted-foreground transition-transform group-open:rotate-180"
          aria-hidden
        />
      </summary>
      <div className="space-y-4 border-t px-4 py-4">
        {extraction.lines.length > 0 ? (
          <ol className="space-y-1.5" aria-label="Extracted lines">
            {extraction.lines.map((line, index) => (
              <li key={index} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="font-mono break-all">{line.text}</span>
                <ConfidenceBadge value={line.confidence} />
              </li>
            ))}
          </ol>
        ) : (
          <p className="text-sm text-muted-foreground">No text was recognised.</p>
        )}
        <div>
          <p className="mb-1 text-xs font-medium text-muted-foreground">Exact OCR output</p>
          <pre className="max-h-64 overflow-auto rounded-lg bg-muted p-3 text-xs whitespace-pre-wrap">
            {extraction.raw_text || " "}
          </pre>
        </div>
      </div>
    </details>
  );
}

export function ReliabilityNotice({ text }: { text: string }) {
  return (
    <Alert>
      <ShieldAlert aria-hidden />
      <AlertTitle>Check before saving</AlertTitle>
      <AlertDescription>{text}</AlertDescription>
    </Alert>
  );
}

interface ExtractionReviewProps {
  extraction: OcrExtraction;
  listId: string;
  listName?: string;
}

/** Review OCR suggestions and save only the confirmed, corrected rows. */
export function ExtractionReview({ extraction, listId, listName }: ExtractionReviewProps) {
  const router = useRouter();
  const save = useSaveOcrItems(listId, extraction.id);
  const [saveError, setSaveError] = useState<string | null>(null);
  const suggestions = extraction.parsed?.items ?? [];

  const form = useForm<ReviewFormValues>({
    resolver: zodResolver(reviewFormSchema),
    defaultValues: { rows: suggestions.map(toReviewRow) },
  });
  const fieldArray = useFieldArray({ control: form.control, name: "rows" });
  const rows = useWatch({ control: form.control, name: "rows" }) ?? [];
  const selected = rows.filter((row) => row.include).length;

  const submit = form.handleSubmit(async ({ rows: reviewed }) => {
    setSaveError(null);
    const items = reviewedItems(reviewed);
    try {
      await save.mutateAsync(items);
      toast.success(
        `Added ${items.length} item${items.length === 1 ? "" : "s"}${listName ? ` to ${listName}` : ""}`,
      );
      router.push(`/lists/${listId}`);
    } catch (error) {
      setSaveError(
        error instanceof ApiError && error.code === "validation_error"
          ? "Some items couldn't be saved. Check the highlighted rows and try again."
          : describeError(error),
      );
    }
  });

  return (
    <form onSubmit={submit} noValidate className="space-y-5" aria-label="Review scanned items">
      <ReliabilityNotice text={extraction.reliability_notice} />
      {extraction.warnings.map((warning) => (
        <Alert key={warning.code} className="border-warning/40">
          <TriangleAlert aria-hidden className="text-warning" />
          <AlertDescription>{warning.message}</AlertDescription>
        </Alert>
      ))}
      <RawTextPanel extraction={extraction} />

      <section aria-labelledby="suggestions-heading" className="space-y-3">
        <div>
          <h2 id="suggestions-heading" className="text-lg font-semibold">
            Suggested items
          </h2>
          <p className="text-sm text-muted-foreground">
            Correct names, quantities and brands, untick anything that isn&apos;t a grocery item,
            and add anything the scan missed. Unclear lines are highlighted.
          </p>
        </div>
        <SuggestionReviewTable
          form={form}
          fieldArray={fieldArray}
          meta={suggestions.map((item) => ({
            warnings: item.warnings,
            ocrConfidence: item.ocr_confidence,
          }))}
          allowAddingRows
          emptyMessage="No items were found in this image. You can add them yourself below."
        />
        <DiscardedLines lines={extraction.parsed?.discarded_lines ?? []} />
      </section>

      {saveError ? (
        <Alert variant="destructive" role="alert">
          <AlertDescription>{saveError}</AlertDescription>
        </Alert>
      ) : null}
      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button type="button" variant="outline" onClick={() => router.push(`/lists/${listId}`)}>
          Cancel
        </Button>
        <Button type="submit" size="lg" disabled={save.isPending || selected === 0}>
          {save.isPending ? <Spinner /> : null}
          {`Add ${selected} item${selected === 1 ? "" : "s"} to the list`}
        </Button>
      </div>
    </form>
  );
}
