import { Store, Trophy } from "lucide-react";

import { PriceTag } from "@/components/catalogue/price-tag";
import { Badge } from "@/components/ui/badge";
import type { Basket, ListComparison } from "@/lib/api/types";
import { formatMoney, formatUnitPrice } from "@/lib/format";
import { cn } from "@/lib/utils";

import { BASKET_STATUS, MISSING_REASONS } from "./labels";

function BasketTotal({ basket, demo }: { basket: Basket; demo: boolean }) {
  return (
    <PriceTag
      amount={basket.total}
      currency="INR"
      dataSource={demo ? "seed" : "none"}
      className="text-lg"
    />
  );
}

/** One card per demo shop: what it can supply, at what total, and what is missing. */
export function ProviderBaskets({ comparison }: { comparison: ListComparison }) {
  const demo = comparison.contains_demo_prices;
  return (
    <section aria-labelledby="providers-heading" className="space-y-3">
      <h2 id="providers-heading" className="text-lg font-semibold">
        Single-shop baskets
      </h2>
      <p className="text-sm text-muted-foreground">
        Everything bought from one shop, using that shop&apos;s cheapest valid offer for each item.
        A shop that cannot supply every item is never shown as the cheapest complete basket.
      </p>
      <ul className="grid gap-4 md:grid-cols-3">
        {comparison.provider_baskets.map((basket) => {
          const code = basket.provider?.code ?? "";
          const best = comparison.cheapest_complete_provider === code;
          return (
            <li
              key={code}
              aria-label={`${basket.provider?.display_name} basket`}
              className={cn(
                "flex flex-col gap-3 rounded-xl border bg-card p-4 shadow-xs",
                best && "border-primary ring-1 ring-primary/40",
              )}
            >
              <div className="flex items-start justify-between gap-2">
                <h3 className="flex items-center gap-2 font-semibold">
                  <Store className="size-4" aria-hidden /> {basket.provider?.display_name}
                </h3>
                <Badge
                  variant={basket.status === "complete" ? "secondary" : "outline"}
                  className={cn(basket.status === "unavailable" && "text-muted-foreground")}
                >
                  {BASKET_STATUS[basket.status]}
                </Badge>
              </div>
              {best ? (
                <p className="inline-flex items-center gap-1.5 text-sm font-medium text-primary">
                  <Trophy className="size-4" aria-hidden /> Cheapest complete basket
                </p>
              ) : null}
              <div>
                <p className="text-xs text-muted-foreground">
                  {basket.status === "complete" ? "Total" : "Total for available items only"}
                </p>
                <BasketTotal basket={basket} demo={demo && basket.lines.length > 0} />
              </div>
              <p className="text-sm">
                {basket.available_count} of {basket.item_count} items available
              </p>
              {basket.missing.length > 0 ? (
                <div className="text-sm">
                  <p className="font-medium">Missing</p>
                  <ul className="list-disc pl-5 text-muted-foreground">
                    {basket.missing.map((m) => (
                      <li key={m.item_id}>
                        <span className="first-letter:uppercase">{m.item_name}</span> —{" "}
                        {MISSING_REASONS[m.reason]}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {basket.lines.length > 0 ? (
                <details className="text-sm">
                  <summary className="cursor-pointer text-primary">Price details</summary>
                  <ul className="mt-2 space-y-2">
                    {basket.lines.map((line) => (
                      <li key={line.item_id} className="flex justify-between gap-2">
                        <span className="min-w-0">
                          <span className="block first-letter:uppercase">{line.item_name}</span>
                          <span className="text-xs text-muted-foreground">
                            {line.packs} × {line.package_label}
                          </span>
                        </span>
                        {line.line_cost ? (
                          <PriceTag
                            amount={line.line_cost}
                            currency="INR"
                            dataSource={line.data_source}
                            className="items-end"
                          />
                        ) : null}
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** The cheapest valid offer per item, from any shop. */
export function CheapestCombination({ comparison }: { comparison: ListComparison }) {
  const mixed = comparison.mixed_basket;
  const best = comparison.provider_baskets.find(
    (b) => b.provider?.code === comparison.cheapest_complete_provider,
  );
  return (
    <section
      aria-labelledby="combination-heading"
      className="space-y-3 rounded-xl border bg-card p-4 shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="combination-heading" className="text-lg font-semibold">
          Cheapest combination
        </h2>
        <Badge variant={mixed.status === "complete" ? "secondary" : "outline"}>
          {mixed.status === "complete" ? "Covers every item" : "Incomplete"}
        </Badge>
      </div>
      <p className="text-sm text-muted-foreground">
        The cheapest valid offer for each item, even when they come from different shops. Buying
        from {mixed.providers.length > 1 ? `${mixed.providers.length} shops` : "one shop"} means{" "}
        {mixed.providers.length > 1 ? "several separate checkouts" : "a single checkout"}.
      </p>
      {mixed.lines.length > 0 ? (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[36rem] text-sm">
            <caption className="sr-only">Cheapest offer per item across shops</caption>
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
              <tr>
                <th scope="col" className="px-3 py-2 font-medium">
                  Item
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Shop
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Offer
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Item total
                </th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {mixed.lines.map((line) => (
                <tr key={line.item_id}>
                  <th
                    scope="row"
                    className="px-3 py-2 text-left font-medium first-letter:uppercase"
                  >
                    {line.item_name}
                  </th>
                  <td className="px-3 py-2">{line.provider.display_name}</td>
                  <td className="px-3 py-2">
                    {line.product_name} · {line.packs} × {line.package_label}
                    {line.unit_price && line.unit_price_basis ? (
                      <span className="block text-xs text-muted-foreground">
                        {formatUnitPrice(line.unit_price, line.unit_price_basis)}
                      </span>
                    ) : null}
                  </td>
                  <td className="px-3 py-2">
                    {line.line_cost ? (
                      <PriceTag
                        amount={line.line_cost}
                        currency="INR"
                        dataSource={line.data_source}
                      />
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {mixed.missing.length > 0 ? (
        <p role="note" className="text-sm text-muted-foreground">
          Unresolved:{" "}
          {mixed.missing.map((m) => `${m.item_name} (${MISSING_REASONS[m.reason]})`).join(", ")}
        </p>
      ) : null}
      <div className="flex flex-wrap items-end justify-between gap-3 border-t pt-3">
        <div>
          <p className="text-xs text-muted-foreground">
            Estimated total{mixed.status === "complete" ? "" : " (items with an offer only)"}
          </p>
          <PriceTag
            amount={mixed.total}
            currency="INR"
            dataSource={mixed.lines.length > 0 ? "seed" : "none"}
            className="text-lg"
          />
        </div>
        {comparison.mixed_savings !== null && best ? (
          <p className="text-sm">
            {comparison.mixed_savings !== "0.00" ? (
              <>
                Saves{" "}
                <span className="font-semibold text-primary">
                  {formatMoney(comparison.mixed_savings)}
                </span>{" "}
                vs the cheapest single shop ({best.provider?.display_name})
              </>
            ) : (
              <>Same as the cheapest single shop ({best.provider?.display_name})</>
            )}
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">
            No single shop can supply every item, so savings vs one shop cannot be calculated.
          </p>
        )}
      </div>
      <p className="text-xs text-muted-foreground">{comparison.notice}</p>
    </section>
  );
}
