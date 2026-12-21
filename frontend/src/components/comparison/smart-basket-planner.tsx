"use client";

import { useState } from "react";

import type { ListComparison } from "@/lib/api/types";

import { formatPaise, optimizeBasket, parsePaise } from "./basket-planner";

export function SmartBasketPlanner({ comparison }: { comparison: ListComparison }) {
  const [fees, setFees] = useState<Record<string, string>>({});
  const [maxStores, setMaxStores] = useState<number | null>(null);
  const [preserveSelections, setPreserveSelections] = useState(true);

  const providers = comparison.provider_baskets.flatMap((basket) =>
    basket.provider ? [basket.provider] : [],
  );
  const limit = Math.min(maxStores ?? providers.length, providers.length);
  const parsedFees = new Map<string, bigint>();
  const invalidProviders = new Set<string>();
  for (const provider of providers) {
    const parsed = parsePaise(fees[provider.code] ?? "0");
    if (parsed === null) invalidProviders.add(provider.code);
    else parsedFees.set(provider.code, parsed);
  }
  const result =
    invalidProviders.size > 0
      ? null
      : optimizeBasket(comparison.items, parsedFees, limit, preserveSelections);

  const budget = comparison.budget.budget === null ? null : parsePaise(comparison.budget.budget);
  const plan = result?.status === "ready" ? result.plan : null;

  return (
    <section
      aria-labelledby="smart-planner-heading"
      className="space-y-4 rounded-xl border bg-card p-4 shadow-xs sm:p-6"
    >
      <div className="space-y-1">
        <h2 id="smart-planner-heading" className="text-lg font-semibold">
          Smart basket planner
        </h2>
        <p className="text-sm text-muted-foreground">
          Explore the lowest estimated total including your assumed delivery fees. This is a
          read-only scenario using demo offers, not real checkout prices.
        </p>
      </div>
      <fieldset className="space-y-3">
        <legend className="text-sm font-medium">Estimated delivery fee per shop (₹)</legend>
        <div className="grid gap-3 sm:grid-cols-3">
          {providers.map((provider) => (
            <label key={provider.code} className="min-w-0 space-y-1 text-sm">
              <span className="block font-medium">{provider.display_name}</span>
              <input
                type="text"
                inputMode="decimal"
                maxLength={15}
                value={fees[provider.code] ?? "0"}
                aria-invalid={invalidProviders.has(provider.code)}
                className="w-full rounded-md border bg-background px-3 py-2 tabular-nums"
                onChange={(event) =>
                  setFees((previous) => ({ ...previous, [provider.code]: event.target.value }))
                }
              />
              {invalidProviders.has(provider.code) ? (
                <span className="block text-xs text-destructive">Enter a nonnegative amount.</span>
              ) : null}
            </label>
          ))}
        </div>
        <p className="text-xs text-muted-foreground">
          Zero is only an assumption. Enter your own fees; ShopWise does not obtain store fees.
        </p>
      </fieldset>
      <div className="flex flex-wrap items-center gap-4 text-sm">
        <label className="flex items-center gap-2">
          Maximum checkouts
          <select
            className="rounded-md border bg-background px-2 py-1"
            value={limit}
            disabled={providers.length === 0}
            onChange={(event) => setMaxStores(Number(event.target.value))}
          >
            {Array.from({ length: providers.length }, (_, i) => (
              <option key={i + 1} value={i + 1}>
                {i + 1}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={preserveSelections}
            className="size-4 accent-primary"
            onChange={(event) => setPreserveSelections(event.target.checked)}
          />
          Keep my valid selected offers
        </label>
      </div>

      <div aria-live="polite" className="space-y-3">
        {plan ? (
          <>
            <dl className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-lg border p-3">
                <dt className="text-xs text-muted-foreground">Product subtotal</dt>
                <dd className="text-lg font-semibold tabular-nums">{formatPaise(plan.subtotal)}</dd>
              </div>
              <div className="rounded-lg border p-3">
                <dt className="text-xs text-muted-foreground">Assumed delivery</dt>
                <dd className="text-lg font-semibold tabular-nums">{formatPaise(plan.fees)}</dd>
              </div>
              <div className="rounded-lg border border-primary bg-accent/40 p-3">
                <dt className="text-xs text-muted-foreground">Estimated total</dt>
                <dd className="text-xl font-semibold tabular-nums">{formatPaise(plan.total)}</dd>
              </div>
            </dl>
            <p className="text-sm">
              <span className="font-medium">
                {plan.stores.length} {plan.stores.length === 1 ? "checkout" : "checkouts"}
              </span>
              {budget !== null
                ? plan.total <= budget
                  ? ` · ${formatPaise(budget - plan.total)} left in your budget`
                  : ` · ${formatPaise(plan.total - budget)} over your budget`
                : " · No budget set"}
            </p>
            <ul className="divide-y rounded-lg border text-sm">
              {plan.lines.map(({ item, offer, cost }) => (
                <li key={item.item_id} className="flex flex-wrap justify-between gap-2 p-3">
                  <div className="min-w-0 space-y-1">
                    <p className="font-medium first-letter:uppercase">{item.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {offer.product_name} · {offer.provider.display_name}
                      {offer.match_type === "alternative" ? " · Alternative" : ""}
                    </p>
                  </div>
                  <span className="shrink-0 font-medium tabular-nums">{formatPaise(cost)}</span>
                </li>
              ))}
            </ul>
            <p className="text-xs text-muted-foreground">
              Finds an exact minimum over eligible offer combinations with fixed, nonnegative fees
              and your checkout limit. No promotions, tax, minimum orders, or cart changes.
            </p>
          </>
        ) : (
          <p role="status" className="rounded-lg border bg-muted/30 p-3 text-sm">
            {result === null || result.status === "invalid-fees"
              ? "Enter a valid delivery fee for each shop."
              : result.status === "empty"
                ? "There are no unpurchased items to plan."
                : result.status === "unresolved"
                  ? `Match every item to an eligible offer first. Unresolved: ${result.names.join(", ")}.`
                  : result.status === "unsupported"
                    ? "This planner supports up to 10 shops."
                    : "No complete basket fits that checkout limit and your selected offers. Try allowing more shops or reviewing your selections."}
          </p>
        )}
      </div>
    </section>
  );
}
