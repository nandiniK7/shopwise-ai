"use client";

import { Info, Plus, Trash2, TriangleAlert } from "lucide-react";
import type { FieldArrayWithId, UseFieldArrayReturn, UseFormReturn } from "react-hook-form";
import { useWatch } from "react-hook-form";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import type { ParsedItem } from "@/lib/api/types";
import { cn } from "@/lib/utils";
import type { ReviewFormValues, ReviewRow } from "@/lib/validation/lists";

import { UnitSelect } from "./unit-select";

/** What the parser/OCR said about a row (absent for rows the user added). */
export interface SuggestionMeta {
  warnings: { code: string; message: string }[];
  /** 0-100 OCR confidence of the source line; undefined when not from OCR. */
  ocrConfidence?: number | null;
}

const DISCARD_REASONS: Record<string, string> = {
  no_item_name: "no item name",
  heading: "looks like a heading",
  too_long: "line too long",
  too_many_items: "more than 100 items",
};

export function toReviewRow(
  item: Pick<ParsedItem, "raw_text" | "name" | "brand" | "quantity" | "unit">,
): ReviewRow {
  return {
    include: true,
    raw_text: item.raw_text,
    name: item.name,
    brand: item.brand ?? "",
    quantity: item.quantity ?? "",
    unit: item.unit ?? "",
  };
}

export const EMPTY_MANUAL_ROW: ReviewRow = {
  include: true,
  manual: true,
  raw_text: "",
  name: "",
  brand: "",
  quantity: "",
  unit: "",
};

/** OCR confidence as a labelled, colour-coded badge (never a bare number). */
export function ConfidenceBadge({ value }: { value: number | null | undefined }) {
  if (value === undefined) return null;
  if (value === null) {
    return (
      <Badge variant="outline" className="font-normal" title="Tesseract gave no confidence">
        OCR confidence unknown
      </Badge>
    );
  }
  const level = value >= 80 ? "high" : value >= 60 ? "medium" : "low";
  return (
    <Badge
      variant="outline"
      className={cn(
        "font-normal tabular-nums",
        level === "high" && "border-success/40 text-success",
        level === "low" && "border-warning/50 bg-warning/10 text-warning",
      )}
      title={`OCR confidence ${value.toFixed(1)}%`}
    >
      {level === "high" ? "Clear" : level === "medium" ? "Fairly clear" : "Unclear"} ·{" "}
      {Math.round(value)}%
    </Badge>
  );
}

export function DiscardedLines({ lines }: { lines: { raw_text: string; reason: string }[] }) {
  if (lines.length === 0) return null;
  return (
    <div className="text-xs text-muted-foreground">
      <p className="font-medium">Skipped lines:</p>
      <ul className="mt-1 flex flex-wrap gap-1.5">
        {lines.map((line, index) => (
          <li key={`${line.raw_text}-${index}`}>
            <Badge variant="outline" className="font-normal">
              “{line.raw_text.slice(0, 40)}” · {DISCARD_REASONS[line.reason] ?? line.reason}
            </Badge>
          </li>
        ))}
      </ul>
    </div>
  );
}

interface SuggestionReviewTableProps {
  form: UseFormReturn<ReviewFormValues>;
  fieldArray: UseFieldArrayReturn<ReviewFormValues, "rows">;
  /** Per-row parser/OCR details, by index (rows added by the user have none). */
  meta: (SuggestionMeta | undefined)[];
  /** Show the "Add an item it missed" button (OCR review). */
  allowAddingRows?: boolean;
  emptyMessage?: string;
}

/**
 * The editable review step shared by "Paste a list" and "Scan a list". Every
 * suggestion can be corrected or unticked; nothing is saved from here.
 */
export function SuggestionReviewTable({
  form,
  fieldArray,
  meta,
  allowAddingRows = false,
  emptyMessage = "No items were found.",
}: SuggestionReviewTableProps) {
  const { fields, append, remove } = fieldArray;
  const rows = useWatch({ control: form.control, name: "rows" }) ?? [];
  const { errors } = form.formState;
  const showConfidence = meta.some((m) => m?.ocrConfidence !== undefined);

  const label = (field: FieldArrayWithId<ReviewFormValues, "rows">, index: number) =>
    field.raw_text ? `“${field.raw_text}”` : `new item ${index + 1}`;

  return (
    <div className="space-y-3">
      {fields.length === 0 ? (
        <Alert>
          <Info aria-hidden />
          <AlertDescription>{emptyMessage}</AlertDescription>
        </Alert>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[680px] text-sm">
            <caption className="sr-only">Suggested items to review before adding</caption>
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
              <tr>
                <th scope="col" className="w-10 p-2 font-medium">
                  <span className="sr-only">Add</span>
                </th>
                <th scope="col" className="p-2 font-medium">
                  Item
                </th>
                <th scope="col" className="w-24 p-2 font-medium">
                  Qty
                </th>
                <th scope="col" className="w-24 p-2 font-medium">
                  Unit
                </th>
                <th scope="col" className="w-36 p-2 font-medium">
                  Brand
                </th>
              </tr>
            </thead>
            <tbody>
              {fields.map((field, index) => {
                const rowErrors = errors.rows?.[index];
                const rowMeta = meta[index];
                const included = rows[index]?.include ?? true;
                const name = rows[index]?.name || field.raw_text || "this item";
                const uncertain = rowMeta?.ocrConfidence != null && rowMeta.ocrConfidence < 60;
                return (
                  <tr
                    key={field.id}
                    className={cn(
                      "border-t align-top",
                      !included && "opacity-50",
                      uncertain && included && "bg-warning/5",
                    )}
                    data-testid="review-row"
                  >
                    <td className="p-2 pt-3">
                      <Checkbox
                        checked={included}
                        onCheckedChange={(checked) =>
                          form.setValue(`rows.${index}.include`, checked === true, {
                            shouldValidate: form.formState.isSubmitted,
                          })
                        }
                        aria-label={`Add ${name}`}
                      />
                    </td>
                    <td className="p-2">
                      <div className="flex items-center gap-1.5">
                        <Input
                          {...form.register(`rows.${index}.name`)}
                          aria-label={`Item name for ${label(field, index)}`}
                          aria-invalid={Boolean(rowErrors?.name)}
                          placeholder={field.manual ? "What did it miss?" : undefined}
                          className="h-8"
                        />
                        {field.manual ? (
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            onClick={() => remove(index)}
                            aria-label={`Remove ${label(field, index)}`}
                          >
                            <Trash2 aria-hidden />
                          </Button>
                        ) : null}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
                        {field.raw_text ? (
                          <span
                            className="max-w-full truncate text-xs text-muted-foreground"
                            title={field.raw_text}
                          >
                            From: “{field.raw_text}”
                          </span>
                        ) : (
                          <span className="text-xs text-muted-foreground">Added by you</span>
                        )}
                        {showConfidence && rowMeta ? (
                          <ConfidenceBadge value={rowMeta.ocrConfidence} />
                        ) : null}
                      </div>
                      {rowMeta?.warnings.map((warning) => (
                        <p
                          key={warning.code}
                          className="mt-1 flex items-start gap-1 text-xs text-warning"
                        >
                          <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
                          {warning.message}
                        </p>
                      ))}
                      {rowErrors?.name ? (
                        <p className="mt-1 text-xs text-destructive">{rowErrors.name.message}</p>
                      ) : null}
                    </td>
                    <td className="p-2">
                      <Input
                        {...form.register(`rows.${index}.quantity`)}
                        aria-label={`Quantity for ${label(field, index)}`}
                        aria-invalid={Boolean(rowErrors?.quantity)}
                        inputMode="decimal"
                        className="h-8"
                      />
                      {rowErrors?.quantity ? (
                        <p className="mt-1 text-xs text-destructive">
                          {rowErrors.quantity.message}
                        </p>
                      ) : null}
                    </td>
                    <td className="p-2">
                      <UnitSelect
                        {...form.register(`rows.${index}.unit`)}
                        aria-label={`Unit for ${label(field, index)}`}
                        aria-invalid={Boolean(rowErrors?.unit)}
                        className="h-8"
                      />
                      {rowErrors?.unit ? (
                        <p className="mt-1 text-xs text-destructive">{rowErrors.unit.message}</p>
                      ) : null}
                    </td>
                    <td className="p-2">
                      <Input
                        {...form.register(`rows.${index}.brand`)}
                        aria-label={`Brand for ${label(field, index)}`}
                        aria-invalid={Boolean(rowErrors?.brand)}
                        className="h-8"
                      />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {allowAddingRows ? (
        <Button type="button" variant="outline" size="sm" onClick={() => append(EMPTY_MANUAL_ROW)}>
          <Plus data-icon="inline-start" aria-hidden />
          Add an item it missed
        </Button>
      ) : null}
      {errors.rows?.root?.message || errors.rows?.message ? (
        <p role="alert" className="text-sm text-destructive">
          {errors.rows?.root?.message ?? errors.rows?.message}
        </p>
      ) : null}
    </div>
  );
}
