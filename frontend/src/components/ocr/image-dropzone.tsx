"use client";

import { ImageUp } from "lucide-react";
import { useId, useRef, useState, type DragEvent } from "react";

import { checkImageFile } from "@/lib/api/ocr";
import { cn } from "@/lib/utils";

interface ImageDropzoneProps {
  onFile: (file: File) => void;
  disabled?: boolean;
}

/** File picker + drag-and-drop. Client checks are for fast feedback only;
 * the server decodes and validates every upload itself. */
export function ImageDropzone({ onFile, disabled = false }: ImageDropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const helpId = useId();
  const errorId = useId();

  function accept(file: File | undefined) {
    if (!file) return;
    const problem = checkImageFile(file);
    setError(problem);
    if (!problem) onFile(file);
  }

  function onDrop(event: DragEvent<HTMLButtonElement>) {
    event.preventDefault();
    setDragging(false);
    if (!disabled) accept(event.dataTransfer.files[0]);
  }

  return (
    <div className="space-y-2">
      <button
        type="button"
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        aria-describedby={error ? `${helpId} ${errorId}` : helpId}
        className={cn(
          "flex w-full flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed bg-muted/30 px-6 py-12 text-center transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-60",
          dragging ? "border-primary bg-accent" : "hover:border-primary/50 hover:bg-muted/50",
          error && "border-destructive/50",
        )}
      >
        <span className="grid size-12 place-items-center rounded-full bg-accent text-accent-foreground">
          <ImageUp className="size-6" aria-hidden />
        </span>
        <span className="text-base font-semibold">Choose a photo of your list</span>
        <span id={helpId} className="text-sm text-muted-foreground">
          or drag and drop it here · JPEG, PNG or WebP · up to 5 MB
        </span>
      </button>
      <input
        ref={inputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        className="sr-only"
        tabIndex={-1}
        aria-label="Photo of your shopping list"
        data-testid="scan-file-input"
        onChange={(event) => {
          accept(event.target.files?.[0]);
          event.target.value = ""; // allow choosing the same file again
        }}
      />
      {error ? (
        <p id={errorId} role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  );
}
