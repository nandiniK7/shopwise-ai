"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowLeft, ClipboardPaste, Wand2 } from "lucide-react";
import { useState } from "react";
import { useFieldArray, useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { useAddItemsBulk, useParseText } from "@/hooks/use-lists";
import { ApiError, describeError } from "@/lib/api/errors";
import type { ParseResponse } from "@/lib/api/types";
import { reviewFormSchema, reviewedItems, type ReviewFormValues } from "@/lib/validation/lists";

import { DiscardedLines, SuggestionReviewTable, toReviewRow } from "./suggestion-review-table";

const MAX_TEXT = 5000;
const EXAMPLE = "Aashirvaad atta 5kg\nTata salt 1 kg\nmilk 2 litres\n2 x 500 g sugar\neggs 12";

/** Parse → review → confirm. Nothing reaches the list until the user presses "Add". */
export function PasteTextDialog({ listId }: { listId: string }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [result, setResult] = useState<ParseResponse | null>(null);
  const [parseError, setParseError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const parse = useParseText();
  const save = useAddItemsBulk(listId);

  const form = useForm<ReviewFormValues>({
    resolver: zodResolver(reviewFormSchema),
    defaultValues: { rows: [] },
  });
  const fieldArray = useFieldArray({ control: form.control, name: "rows" });
  const { fields } = fieldArray;
  const rows = useWatch({ control: form.control, name: "rows" });
  const selected = rows.filter((row) => row.include).length;

  function close(next: boolean) {
    setOpen(next);
    if (!next) {
      // Closing discards unconfirmed suggestions: nothing was saved.
      setText("");
      setResult(null);
      setParseError(null);
      setSaveError(null);
      form.reset({ rows: [] });
    }
  }

  async function handleParse() {
    setParseError(null);
    try {
      const parsed = await parse.mutateAsync(text);
      setResult(parsed);
      form.reset({ rows: parsed.items.map(toReviewRow) });
    } catch (error) {
      setParseError(describeError(error));
    }
  }

  const handleSave = form.handleSubmit(async ({ rows: reviewed }) => {
    setSaveError(null);
    const items = reviewedItems(reviewed);
    try {
      await save.mutateAsync(items);
      toast.success(`Added ${items.length} item${items.length === 1 ? "" : "s"}`);
      close(false);
    } catch (error) {
      setSaveError(
        error instanceof ApiError && error.code === "validation_error"
          ? "Some items couldn't be saved. Check the highlighted rows and try again."
          : describeError(error),
      );
    }
  });

  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogTrigger asChild>
        <Button variant="outline">
          <ClipboardPaste data-icon="inline-start" aria-hidden />
          Paste a list
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-4xl">
        {result === null ? (
          <>
            <DialogHeader>
              <DialogTitle>Paste a shopping list</DialogTitle>
              <DialogDescription>
                One item per line, or separate them with commas. You&apos;ll review every item
                before anything is added.
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-2">
              <label htmlFor="paste-text" className="text-sm font-medium">
                Your list
              </label>
              <Textarea
                id="paste-text"
                value={text}
                onChange={(event) => setText(event.target.value)}
                maxLength={MAX_TEXT}
                rows={9}
                placeholder={EXAMPLE}
                className="font-mono text-sm"
                aria-describedby="paste-text-help"
              />
              <p
                id="paste-text-help"
                className="flex justify-between text-xs text-muted-foreground"
              >
                <span>Quantities like 5kg, 2 x 500 g, ½ kg and 12 eggs are recognised.</span>
                <span>
                  {text.length}/{MAX_TEXT}
                </span>
              </p>
              {parseError ? (
                <Alert variant="destructive" role="alert">
                  <AlertDescription>{parseError}</AlertDescription>
                </Alert>
              ) : null}
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => close(false)}>
                Cancel
              </Button>
              <Button
                type="button"
                onClick={() => void handleParse()}
                disabled={text.trim() === "" || parse.isPending}
              >
                {parse.isPending ? <Spinner /> : <Wand2 data-icon="inline-start" aria-hidden />}
                {parse.isPending ? "Reading items…" : "Read items"}
              </Button>
            </DialogFooter>
          </>
        ) : (
          <form onSubmit={handleSave} noValidate>
            <DialogHeader>
              <DialogTitle>
                Review {fields.length} suggested item{fields.length === 1 ? "" : "s"}
              </DialogTitle>
              <DialogDescription>
                Correct anything that looks wrong and untick items you don&apos;t want. Missing
                quantities are fine to leave empty.
              </DialogDescription>
            </DialogHeader>

            <div className="my-5 space-y-3">
              <SuggestionReviewTable
                form={form}
                fieldArray={fieldArray}
                meta={result.items.map((item) => ({ warnings: item.warnings }))}
                emptyMessage="No items were found in that text."
              />
              <DiscardedLines lines={result.discarded_lines} />
              {saveError ? (
                <Alert variant="destructive" role="alert">
                  <AlertDescription>{saveError}</AlertDescription>
                </Alert>
              ) : null}
            </div>

            <DialogFooter className="sm:justify-between">
              <Button type="button" variant="ghost" onClick={() => setResult(null)}>
                <ArrowLeft data-icon="inline-start" aria-hidden />
                Edit text
              </Button>
              <div className="flex flex-col-reverse gap-2 sm:flex-row">
                <Button type="button" variant="outline" onClick={() => close(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={save.isPending || selected === 0}>
                  {save.isPending ? <Spinner /> : null}
                  {`Add ${selected} item${selected === 1 ? "" : "s"}`}
                </Button>
              </div>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
