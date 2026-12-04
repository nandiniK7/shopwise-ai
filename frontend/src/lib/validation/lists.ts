/**
 * Form schemas for lists and items, mirroring the API rules
 * (docs/api-specification.md §4.1, §5.1). Money and quantities stay strings:
 * the frontend never does arithmetic on them.
 */
import { z } from "zod";

export const UNITS = [
  { value: "g", label: "g" },
  { value: "kg", label: "kg" },
  { value: "ml", label: "ml" },
  { value: "l", label: "l" },
  { value: "pc", label: "pc" },
  { value: "dozen", label: "dozen" },
  { value: "mg", label: "mg" },
] as const;

export type UnitCode = (typeof UNITS)[number]["value"];
const UNIT_CODES = UNITS.map((unit) => unit.value) as [UnitCode, ...UnitCode[]];

const BUDGET = /^\d{1,10}(\.\d{1,2})?$/;
const QUANTITY = /^\d{1,9}(\.\d{1,3})?$/;

export const listFormSchema = z.object({
  name: z.string().trim().min(1, "Give the list a name.").max(100, "Use at most 100 characters."),
  budget: z
    .string()
    .trim()
    .refine((value) => value === "" || BUDGET.test(value), {
      message: "Enter an amount like 2500 or 2500.50.",
    }),
});

export type ListFormValues = z.infer<typeof listFormSchema>;

/** "" means "no budget" (null for the API). */
export function budgetForApi(budget: string): string | null {
  return budget.trim() === "" ? null : budget.trim();
}

export const itemFields = {
  name: z.string().trim().min(1, "Enter what to buy.").max(200, "Use at most 200 characters."),
  brand: z.string().trim().max(100, "Use at most 100 characters."),
  quantity: z
    .string()
    .trim()
    .refine((value) => value === "" || (QUANTITY.test(value) && Number(value) > 0), {
      message: "Enter a number above 0, like 2 or 1.5.",
    }),
  unit: z.union([z.enum(UNIT_CODES), z.literal("")]),
};

function quantityAndUnitTogether(values: { quantity: string; unit: string }, ctx: z.RefinementCtx) {
  if (values.quantity !== "" && values.unit === "") {
    ctx.addIssue({ code: "custom", path: ["unit"], message: "Choose a unit." });
  }
  if (values.quantity === "" && values.unit !== "") {
    ctx.addIssue({ code: "custom", path: ["quantity"], message: "Enter a quantity." });
  }
}

export const itemFormSchema = z.object(itemFields).superRefine(quantityAndUnitTogether);
export type ItemFormValues = z.infer<typeof itemFormSchema>;

/** Form values -> API fields (empty strings become null; quantity/unit together). */
export function itemForApi(values: ItemFormValues) {
  const hasQuantity = values.quantity !== "" && values.unit !== "";
  return {
    name: values.name.trim(),
    brand: values.brand.trim() === "" ? null : values.brand.trim(),
    quantity: hasQuantity ? values.quantity : null,
    unit: hasQuantity ? (values.unit as UnitCode) : null,
  };
}

/**
 * One editable row in the paste-text review table. Only rows the user keeps
 * ("include") are validated: an unticked row is simply not saved.
 */
export const reviewRowSchema = z
  .object({
    include: z.boolean(),
    /** Added by the user (not from the parser/OCR): it has no original line. */
    manual: z.boolean().optional(),
    raw_text: z.string(),
    name: z.string(),
    brand: z.string(),
    quantity: z.string(),
    unit: z.string(),
  })
  .superRefine((row, ctx) => {
    if (!row.include) return;
    for (const field of ["name", "brand", "quantity", "unit"] as const) {
      const result = itemFields[field].safeParse(row[field]);
      if (!result.success) {
        ctx.addIssue({ code: "custom", path: [field], message: result.error.issues[0].message });
      }
    }
    quantityAndUnitTogether(row, ctx);
  });

export const reviewFormSchema = z.object({
  rows: z.array(reviewRowSchema).refine((rows) => rows.some((row) => row.include), {
    message: "Select at least one item to add.",
  }),
});

export type ReviewFormValues = z.infer<typeof reviewFormSchema>;

export type ReviewRow = ReviewFormValues["rows"][number];

/**
 * Confirmed rows -> bulk items. raw_text is the original line, untouched; a row
 * the user typed in themselves has none, so it gets a readable composition.
 */
export function reviewedItems(rows: ReviewRow[]) {
  return rows
    .filter((row) => row.include)
    .map((row) => {
      const item = itemForApi(row as ItemFormValues);
      const composed = [item.brand, item.name, item.quantity && `${item.quantity} ${item.unit}`]
        .filter(Boolean)
        .join(" ");
      return { raw_text: row.manual || !row.raw_text ? composed : row.raw_text, ...item };
    });
}
