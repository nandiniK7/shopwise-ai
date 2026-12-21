import { strict as assert } from "node:assert";
import { test } from "vitest";

import {
  formatPaise,
  optimizeBasket,
  parsePaise,
  type PlannerItem,
  type PlannerOffer,
} from "./basket-planner";

function offer(
  id: string,
  store: string,
  cost: string,
  overrides: Partial<PlannerOffer> = {},
): PlannerOffer {
  return {
    offer_id: id,
    product_name: id,
    provider: { code: store, display_name: store },
    status: "valid",
    currency: "INR",
    line_cost: cost,
    match_type: "exact",
    eligible: true,
    data_source: "seed",
    ...overrides,
  };
}

function item(
  id: string,
  options: PlannerOffer[],
  overrides: Partial<PlannerItem> = {},
): PlannerItem {
  return {
    item_id: id,
    name: id,
    status: "priced",
    selected_offer_id: null,
    options,
    ...overrides,
  };
}

function fees(a = 0, b = 0, c = 0) {
  return new Map([
    ["a", BigInt(a)],
    ["b", BigInt(b)],
    ["c", BigInt(c)],
  ]);
}

const items = [
  item("rice", [offer("rice-a", "a", "10"), offer("rice-b", "b", "14")]),
  item("milk", [offer("milk-a", "a", "14"), offer("milk-b", "b", "10")]),
];

test("money parsing and formatting use exact paise", () => {
  assert.equal(parsePaise("0.01"), BigInt(1));
  assert.equal(parsePaise("12.3"), BigInt(1230));
  assert.equal(formatPaise(BigInt(-101)), "-₹1.01");
  assert.equal(formatPaise(BigInt(12345678)), "₹1,23,456.78");
  for (const bad of ["", "-1", "1.001", "1e2", "NaN", "1,000"]) {
    assert.equal(parsePaise(bad), null);
  }
});

test("zero fees choose the cheapest mixed basket", () => {
  const result = optimizeBasket(items, fees(), 3, true);
  assert.equal(result.status, "ready");
  if (result.status !== "ready") return;
  assert.equal(result.plan.total, BigInt(2000));
  assert.deepEqual(result.plan.stores, ["a", "b"]);
});

test("delivery fees can reverse the cheapest product-only recommendation", () => {
  const result = optimizeBasket(items, fees(500, 500), 3, true);
  assert.equal(result.status, "ready");
  if (result.status !== "ready") return;
  assert.equal(result.plan.total, BigInt(2900));
  assert.equal(result.plan.stores.length, 1);
  assert.equal(result.plan.fees, BigInt(500));
});

test("limit checkouts, even when splitting would be cheaper", () => {
  const result = optimizeBasket(items, fees(), 1, true);
  assert.equal(result.status, "ready");
  if (result.status !== "ready") return;
  assert.equal(result.plan.total, BigInt(2400));
  assert.deepEqual(result.plan.stores, ["a"]);
});

test("fees are charged only to stores actually used", () => {
  const result = optimizeBasket([items[0]], fees(10, 0, 900), 3, true);
  assert.equal(result.status, "ready");
  if (result.status !== "ready") return;
  assert.equal(result.plan.total, BigInt(1010));
  assert.equal(result.plan.fees, BigInt(10));
});

test("valid user selection is preserved, including an explicitly chosen alternative", () => {
  const list = [
    item("rice", [offer("cheap", "a", "10"), offer("selected", "b", "19", { eligible: false })], {
      selected_offer_id: "selected",
    }),
  ];
  const locked = optimizeBasket(list, fees(), 3, true);
  const unlocked = optimizeBasket(list, fees(), 3, false);
  assert.equal(locked.status, "ready");
  assert.equal(unlocked.status, "ready");
  if (locked.status !== "ready" || unlocked.status !== "ready") return;
  assert.equal(locked.plan.lines[0].offer.offer_id, "selected");
  assert.equal(unlocked.plan.lines[0].offer.offer_id, "cheap");
});

test("ineligible, incompatible, out-of-stock, and non-INR offers cannot win", () => {
  const list = [
    item("rice", [
      offer("alt", "a", "1", { eligible: false }),
      offer("out", "a", "1", { status: "out_of_stock" }),
      offer("incompatible", "a", "1", { status: "incompatible_unit" }),
      offer("other currency", "a", "1", { currency: "USD" }),
      offer("good", "b", "20"),
    ]),
  ];
  const result = optimizeBasket(list, fees(), 3, true);
  assert.equal(result.status, "ready");
  if (result.status !== "ready") return;
  assert.equal(result.plan.total, BigInt(2000));
});

test("unresolved items cannot be quietly dropped", () => {
  assert.deepEqual(optimizeBasket([...items, item("missing", [])], fees(), 3, true), {
    status: "unresolved",
    names: ["missing"],
  });
});

test("purchased items are excluded and an all-completed list is empty", () => {
  const completed = item("bought", [], { status: "completed" });
  assert.deepEqual(optimizeBasket([completed], fees(), 3, true), { status: "empty" });
  const result = optimizeBasket([completed, items[0]], fees(), 3, true);
  assert.equal(result.status, "ready");
  if (result.status !== "ready") return;
  assert.equal(result.plan.lines.length, 1);
});

test("no complete plan under the selected checkout limit", () => {
  const list = [item("a only", [offer("a", "a", "1")]), item("b only", [offer("b", "b", "1")])];
  assert.deepEqual(optimizeBasket(list, fees(), 1, true), { status: "no-plan" });
});

test("invalid fees and excessive provider counts are rejected", () => {
  assert.deepEqual(optimizeBasket(items, fees(-1), 2, true), { status: "invalid-fees" });
  assert.deepEqual(optimizeBasket(items, new Map(), 2, true), { status: "invalid-fees" });
  const options = Array.from({ length: 11 }, (_, i) => offer(String(i), String(i), "1"));
  assert.deepEqual(optimizeBasket([item("x", options)], fees(), 10, true), {
    status: "unsupported",
  });
});

test("matches a brute-force assignment oracle across varied costs and fee scenarios", () => {
  for (let seed = 0; seed < 100; seed += 1) {
    const generated = Array.from({ length: 4 }, (_, i) =>
      item(
        String(i),
        ["a", "b", "c"].map((store, j) =>
          offer(`${i}-${store}`, store, String(1 + ((seed * (j + 3) + i * 7 + j * 11) % 25))),
        ),
      ),
    );
    const charges = fees((seed % 9) * 100, (seed % 5) * 100, (seed % 7) * 100);
    const limit = (seed % 3) + 1;
    let expected: bigint | undefined;
    for (const a of generated[0].options)
      for (const b of generated[1].options)
        for (const c of generated[2].options)
          for (const d of generated[3].options) {
            const selected = [a, b, c, d];
            const stores = new Set(selected.map((o) => o.provider.code));
            if (stores.size > limit) continue;
            const cost = selected.reduce((sum, o) => sum + parsePaise(o.line_cost!)!, BigInt(0));
            const total = [...stores].reduce((sum, store) => sum + charges.get(store)!, cost);
            if (expected === undefined || total < expected) expected = total;
          }
    const result = optimizeBasket(generated, charges, limit, true);
    assert.equal(result.status, "ready");
    if (result.status === "ready") assert.equal(result.plan.total, expected);
  }
});
