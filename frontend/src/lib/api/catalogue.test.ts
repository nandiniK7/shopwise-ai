import { describe, expect, it } from "vitest";

import { productQueryString } from "./catalogue";

describe("productQueryString", () => {
  it("drops empty values and repeats list parameters", () => {
    expect(
      productQueryString({
        q: "atta",
        category: "",
        brand: ["Amul", "Nandini"],
        in_stock: true,
        min_price: undefined,
        offset: 0,
      }),
    ).toBe("q=atta&brand=Amul&brand=Nandini&in_stock=true&offset=0");
  });

  it("encodes user text safely", () => {
    expect(productQueryString({ q: "haldiram's & co" })).toBe("q=haldiram%27s+%26+co");
  });
});
