/** Read-only what-if optimization over the API's already evaluated offer costs. */
export type PlannerOffer = {
  offer_id: string;
  product_name: string;
  provider: { code: string; display_name: string };
  currency: string;
  status: string;
  eligible: boolean;
  line_cost: string | null;
  match_type: string;
  data_source: string;
};

export type PlannerItem = {
  item_id: string;
  name: string;
  status: string;
  selected_offer_id: string | null;
  options: PlannerOffer[];
};

export type PlannerLine = {
  item: PlannerItem;
  offer: PlannerOffer;
  cost: bigint;
};

export type BasketPlan = {
  lines: PlannerLine[];
  stores: string[];
  subtotal: bigint;
  fees: bigint;
  total: bigint;
};

export type PlannerResult =
  | { status: "ready"; plan: BasketPlan }
  | { status: "empty" | "unsupported" | "no-plan" | "invalid-fees" }
  | { status: "unresolved"; names: string[] };

const ZERO = BigInt(0);
const HUNDRED = BigInt(100);
const MAX_PROVIDERS = 10;

/** Parse decimal rupees without binary floating-point rounding. */
export function parsePaise(value: string): bigint | null {
  if (!/^\d{1,12}(?:\.\d{1,2})?$/.test(value)) return null;
  const [whole, fraction = ""] = value.split(".");
  return BigInt(whole) * HUNDRED + BigInt(fraction.padEnd(2, "0") || "0");
}

export function formatPaise(value: bigint): string {
  const sign = value < ZERO ? "-" : "";
  const absolute = value < ZERO ? -value : value;
  return `${sign}₹${(absolute / HUNDRED).toLocaleString("en-IN")}.${(
    absolute % HUNDRED
  ).toString().padStart(2, "0")}`;
}

function compareLines(a: PlannerLine, b: PlannerLine): number {
  if (a.cost !== b.cost) return a.cost < b.cost ? -1 : 1;
  return (
    a.offer.provider.code.localeCompare(b.offer.provider.code) ||
    a.offer.offer_id.localeCompare(b.offer.offer_id)
  );
}

/**
 * Enumerate every permitted store subset. For each, select the cheapest compatible offer
 * for every unpurchased item, then charge the fees only for stores actually used.
 * A globally optimal plan has a store subset in this enumeration: replacing any of its
 * items by a cheaper offer in that subset cannot increase product cost or store fees.
 * Fees must be nonnegative. With 10 providers there are at most 1,023 subsets.
 */
export function optimizeBasket(
  items: PlannerItem[],
  feesByStore: ReadonlyMap<string, bigint>,
  maxStores: number,
  preserveSelections: boolean,
): PlannerResult {
  const active = items.filter((item) => item.status !== "completed");
  if (active.length === 0) return { status: "empty" };
  if (!Number.isInteger(maxStores) || maxStores < 1) return { status: "no-plan" };

  const choices = active.map((item) => {
    const available = item.options.flatMap((offer): PlannerLine[] => {
      if (offer.status !== "valid" || offer.currency !== "INR" || offer.line_cost === null)
        return [];
      const cost = parsePaise(offer.line_cost);
      return cost === null ? [] : [{ item, offer, cost }];
    });
    const locked = preserveSelections
      ? available.find(({ offer }) => offer.offer_id === item.selected_offer_id)
      : undefined;
    const candidates = locked ? [locked] : available.filter(({ offer }) => offer.eligible);
    const byStore = new Map<string, PlannerLine>();
    for (const candidate of candidates) {
      const code = candidate.offer.provider.code;
      const previous = byStore.get(code);
      if (!previous || compareLines(candidate, previous) < 0) byStore.set(code, candidate);
    }
    return { item, lines: [...byStore.values()].sort(compareLines) };
  });
  const missing = choices.filter(({ lines }) => lines.length === 0).map(({ item }) => item.name);
  if (missing.length) return { status: "unresolved", names: missing };

  const stores = [...new Set(choices.flatMap(({ lines }) => lines.map(
    ({ offer }) => offer.provider.code,
  )))].sort();
  if (stores.length > MAX_PROVIDERS) return { status: "unsupported" };
  if (stores.some((code) => !feesByStore.has(code) || feesByStore.get(code)! < ZERO))
    return { status: "invalid-fees" };

  let best: BasketPlan | null = null;
  for (let mask = 1; mask < 2 ** stores.length; mask += 1) {
    const subset = stores.filter((_, index) => (mask & (1 << index)) !== 0);
    if (subset.length > maxStores) continue;
    const allowed = new Set(subset);
    const lines: PlannerLine[] = [];
    for (const itemChoices of choices) {
      const line = itemChoices.lines.find(({ offer }) => allowed.has(offer.provider.code));
      if (!line) break;
      lines.push(line);
    }
    if (lines.length !== choices.length) continue;

    const used = [...new Set(lines.map(({ offer }) => offer.provider.code))].sort();
    const subtotal = lines.reduce((sum, line) => sum + line.cost, ZERO);
    const fees = used.reduce((sum, code) => sum + feesByStore.get(code)!, ZERO);
    const total = subtotal + fees;
    const plan = { lines, stores: used, subtotal, fees, total };
    if (
      !best ||
      total < best.total ||
      (total === best.total && used.length < best.stores.length)
    ) {
      best = plan;
    }
  }
  return best ? { status: "ready", plan: best } : { status: "no-plan" };
}
