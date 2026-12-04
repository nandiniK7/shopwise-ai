import { describe, expect, it } from "vitest";

import { formatMoney, formatUnitPrice } from "./format";

describe("formatMoney", () => {
  it.each([
    ["1874.00", "₹1,874.00"],
    ["0.10", "₹0.10"],
    ["230", "₹230.00"],
    ["123456.78", "₹1,23,456.78"], // Indian digit grouping
  ])("%s → %s", (amount, expected) => {
    expect(formatMoney(amount)).toBe(expected);
  });

  it("keeps every digit of large amounts exact (no float rounding)", () => {
    expect(formatMoney("9999999999.99")).toBe("₹9,99,99,99,999.99");
  });

  it("rejects values that are not decimal strings", () => {
    expect(() => formatMoney("1e3")).toThrow();
    expect(() => formatMoney("abc")).toThrow();
  });
});

describe("formatUnitPrice", () => {
  it("formats per-kg, per-litre and per-piece prices", () => {
    expect(formatUnitPrice("53.00", "per_kg")).toBe("₹53.00 / kg");
    expect(formatUnitPrice("68.00", "per_litre")).toBe("₹68.00 / l");
    expect(formatUnitPrice("7.00", "per_piece")).toBe("₹7.00 / pc");
  });

  it("rejects unknown bases", () => {
    expect(() => formatUnitPrice("1.00", "per_furlong")).toThrow();
  });
});
