"use client";

import { ArrowLeft, RotateCw, ScanText, X } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { ErrorState, PageLoader } from "@/components/feedback/states";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Spinner } from "@/components/ui/spinner";
import { useList } from "@/hooks/use-lists";
import { useExtraction, useOcrUpload } from "@/hooks/use-ocr";
import { describeError } from "@/lib/api/errors";
import { describeOcrError, type UploadProgress } from "@/lib/api/ocr";

import { ExtractionReview } from "./extraction-review";
import { ImageDropzone } from "./image-dropzone";

interface Selected {
  file: File;
  /** A local blob: URL for the preview (the image is only uploaded once, by "Scan"). */
  previewUrl: string;
}

/** The chosen file and its preview URL; the URL is revoked when replaced or on unmount. */
function useSelectedImage() {
  const [selected, setSelected] = useState<Selected | null>(null);
  const current = useRef<string | null>(null);

  useEffect(
    () => () => {
      if (current.current) URL.revokeObjectURL(current.current);
    },
    [],
  );

  function choose(file: File | null) {
    if (current.current) URL.revokeObjectURL(current.current);
    current.current = file ? URL.createObjectURL(file) : null;
    setSelected(file && current.current ? { file, previewUrl: current.current } : null);
  }

  return [selected, choose] as const;
}

export function ScanView() {
  const { listId } = useParams<{ listId: string }>();
  const reopenId = useSearchParams().get("extraction");
  const list = useList(listId);
  const [selected, choose] = useSelectedImage();
  const file = selected?.file ?? null;
  const preview = selected?.previewUrl ?? null;
  const [progress, setProgress] = useState<UploadProgress | null>(null);
  const upload = useOcrUpload(listId, setProgress);
  const stored = useExtraction(upload.data ? null : reopenId);
  const extraction = upload.data ?? stored.data;

  const percent = progress ? Math.round((progress.loaded / progress.total) * 100) : 0;
  const uploadDone = progress !== null && progress.loaded >= progress.total;

  function start() {
    if (!file) return;
    setProgress(null);
    upload.mutate(file);
  }

  function reset() {
    upload.reset();
    setProgress(null);
    choose(null);
  }

  const header = (
    <div className="space-y-4">
      <Link
        href={`/lists/${listId}`}
        className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <ArrowLeft className="size-4" aria-hidden />
        {list.data ? list.data.name : "Back to the list"}
      </Link>
      <div className="space-y-1.5">
        <h1 className="text-3xl font-semibold">Scan a list</h1>
        <p className="text-muted-foreground">
          Upload a photo or screenshot of a shopping list. You&apos;ll review every item before
          anything is added{list.data ? ` to “${list.data.name}”` : ""}.
        </p>
      </div>
    </div>
  );

  if (list.isError) {
    return (
      <div className="space-y-6">
        {header}
        <ErrorState title="We couldn't open this list" message={describeError(list.error)} />
      </div>
    );
  }
  if (reopenId && stored.isPending && !upload.data) return <PageLoader label="Loading the scan…" />;

  return (
    <div className="space-y-6">
      {header}
      {extraction ? (
        extraction.status === "succeeded" ? (
          <ExtractionReview extraction={extraction} listId={listId} listName={list.data?.name} />
        ) : (
          <ErrorState
            title="This scan failed"
            message="The text in this image couldn't be read. Try another photo."
            onRetry={reset}
          />
        )
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div className="space-y-4">
            {file && preview ? (
              <figure className="overflow-hidden rounded-xl border bg-card">
                {/* eslint-disable-next-line @next/next/no-img-element -- local blob preview */}
                <img
                  src={preview}
                  alt={`Preview of ${file.name}`}
                  className="max-h-[420px] w-full bg-muted object-contain"
                />
                <figcaption className="flex items-center justify-between gap-2 border-t px-4 py-2 text-sm">
                  <span className="truncate">{file.name}</span>
                  <span className="shrink-0 text-muted-foreground">
                    {(file.size / 1024 / 1024).toFixed(1)} MB
                  </span>
                </figcaption>
              </figure>
            ) : (
              <ImageDropzone onFile={choose} disabled={upload.isPending} />
            )}
          </div>

          <div className="space-y-4">
            {upload.isPending ? (
              <div
                role="status"
                aria-live="polite"
                className="space-y-3 rounded-xl border bg-card p-5"
              >
                <p className="flex items-center gap-2 font-medium">
                  <Spinner className="text-primary" />
                  {uploadDone ? "Reading the text…" : `Uploading… ${percent}%`}
                </p>
                <Progress value={uploadDone ? 100 : percent} aria-label="Upload progress" />
                <p className="text-sm text-muted-foreground">
                  {uploadDone
                    ? "Text recognition can take up to 30 seconds for large photos."
                    : "Sending the image securely. It is never stored."}
                </p>
              </div>
            ) : upload.isError ? (
              <ErrorState
                title="We couldn't read that image"
                message={describeOcrError(upload.error)}
              />
            ) : file ? (
              <div className="space-y-3 rounded-xl border bg-card p-5">
                <p className="font-medium">Ready to scan</p>
                <p className="text-sm text-muted-foreground">
                  Clear, well-lit photos of printed or neatly written lists work best.
                </p>
              </div>
            ) : (
              <ul className="space-y-2 rounded-xl border bg-card p-5 text-sm text-muted-foreground">
                <li>• Lay the list flat, in good light, and fill the frame.</li>
                <li>• Printed lists, receipts and screenshots read best.</li>
                <li>• Handwriting works sometimes; you&apos;ll correct anything it gets wrong.</li>
              </ul>
            )}

            {file ? (
              <div className="flex flex-wrap gap-2">
                <Button size="lg" onClick={start} disabled={upload.isPending}>
                  {upload.isError ? (
                    <RotateCw data-icon="inline-start" aria-hidden />
                  ) : (
                    <ScanText data-icon="inline-start" aria-hidden />
                  )}
                  {upload.isError ? "Try again" : "Scan this image"}
                </Button>
                <Button size="lg" variant="outline" onClick={reset} disabled={upload.isPending}>
                  <X data-icon="inline-start" aria-hidden />
                  Choose another
                </Button>
              </div>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
