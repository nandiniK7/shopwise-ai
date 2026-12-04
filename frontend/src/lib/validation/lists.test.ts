import { describe, expect, it } from "vitest";

import {
  budgetForApi,
  itemFormSchema,
  itemForApi,
  listFormSchema,
  reviewFormSchema,
} from "./lists";

const row = (overrides: Record<string, unknown> = {}) => ({
  include: true,
  raw_text: "milk 2",
  name: "milk",
  brand: "",
  quantity: "",
  unit: "",
  ...overrides,
});

describe("listFormSchema", () => {
  it.each(["", "2500", "2500.5", "2500.50", "0"])("accepts budget %j", (budget) => {
    expect(listFormSchema.safeParse({ name: "Weekly", budget }).success).toBe(true);
  });

  it.each(["-1", "1.005", "abc", "1e3", "12345678901"])("rejects budget %j", (budget) => {
    expect(listFormSchema.safeParse({ name: "Weekly", budget }).success).toBe(false);
  });

  it("requires a name", () => {
    expect(listFormSchema.safeParse({ name: "   ", budget: "" }).success).toBe(false);
  });

  it("maps an empty budget to null (clears it)", () => {
    expect(budgetForApi("  ")).toBeNull();
    expect(budgetForApi(" 99.5 ")).toBe("99.5");
  });
});

describe("itemFormSchema", () => {
  it("needs quantity and unit together", () => {
    const missingUnit = itemFormSchema.safeParse({
      name: "milk",
      brand: "",
      quantity: "2",
      unit: "",
    });
    expect(missingUnit.error?.issues[0]).toMatchObject({
      path: ["unit"],
      message: "Choose a unit.",
    });
    const missingQty = itemFormSchema.safeParse({
      name: "milk",
      brand: "",
      quantity: "",
      unit: "l",
    });
    expect(missingQty.error?.issues[0]).toMatchObject({ path: ["quantity"] });
  });

  it.each(["0", "-1", "1.0001", "abc"])("rejects quantity %j", (quantity) => {
    expect(itemFormSchema.safeParse({ name: "x", brand: "", quantity, unit: "kg" }).success).toBe(
      false,
    );
  });

  it("converts empty strings to nulls for the API", () => {
    expect(itemForApi({ name: " atta ", brand: "  ", quantity: "", unit: "" })).toEqual({
      name: "atta",
      brand: null,
      quantity: null,
      unit: null,
    });
    expect(itemForApi({ name: "atta", brand: "Aashirvaad", quantity: "5", unit: "kg" })).toEqual({
      name: "atta",
      brand: "Aashirvaad",
      quantity: "5",
      unit: "kg",
    });
  });
});

describe("reviewFormSchema", () => {
  it("validates only the rows the user keeps", () => {
    const result = reviewFormSchema.safeParse({
      rows: [row(), row({ include: false, name: "", quantity: "2" })],
    });
    expect(result.success).toBe(true);
  });

  it("flags a kept row with a quantity but no unit", () => {
    const result = reviewFormSchema.safeParse({ rows: [row({ quantity: "2" })] });
    expect(result.error?.issues[0]).toMatchObject({ path: ["rows", 0, "unit"] });
  });

  it("requires at least one row to be kept", () => {
    const result = reviewFormSchema.safeParse({ rows: [row({ include: false })] });
    expect(result.error?.issues[0].message).toBe("Select at least one item to add.");
  });
});
