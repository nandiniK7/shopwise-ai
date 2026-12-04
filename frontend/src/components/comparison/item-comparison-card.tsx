"use client";

import { ChevronDown, ChevronUp } from "lucide-react";
import { useId, useState } from "react";
import { toast } from "sonner";

import { PriceTag } from "@/components/catalogue/price-tag";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useChooseOffer } from "@/hooks/use-comparison";
import { describeError } from "@/lib/api/errors";
import type { ComparisonOption, ItemComparison } from "@/lib/api/types";
import { formatMoney, formatUnitPrice } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ITEM_STATUS, OFFER_STATUS } from "./labels";

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm font-medium tabular-nums">{children}</dd>
    </div>
  );
}

/** Pack, unit price, packs, purchased, surplus and total for the offer the plan uses. */
function ChosenOffer({ option }: { option: ComparisonOption }) {
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
      <Fact label="Shop">{option.provider.display_name}</Fact>
      <Fact label="Pack">{option.package_label ?? "unknown"}</Fact>
      <Fact label="Pack price">
        <PriceTag
          amount={option.price}
          currency={option.currency}
          dataSource={option.data_source}
        />
      </Fact>
      <Fact label="Unit price">
        {option.unit_price && option.unit_price_basis
          ? formatUnitPrice(option.unit_price, option.unit_price_basis, option.currency)
          : "—"}
      </Fact>
      <Fact label="Packs needed">{option.packs ?? "—"}</Fact>
      <Fact label="You get">{option.purchased_quantity ?? "—"}</Fact>
      <Fact label="Left over">
        {option.surplus_quantity === null || option.surplus_quantity.startsWith("0 ")
          ? "none"
          : option.surplus_quantity}
      </Fact>
      <Fact label="Total">
        {option.line_cost ? (
          <PriceTag
            amount={option.line_cost}
            currency={option.currency}
            dataSource={option.data_source}
          />
        ) : (
          "—"
        )}
      </Fact>
    </dl>
  );
}

function OptionsTable({
  item,
  onChoose,
  choosing,
}: {
  item: ItemComparison;
  onChoose: (option: ComparisonOption) => void;
  choosing: boolean;
}) {
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full min-w-[44rem] text-sm">
        <caption className="sr-only">All offers for {item.name}, cheapest total first</caption>
        <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
          <tr>
            {[
              "Shop & product",
              "Pack price",
              "Unit price",
              "Packs",
              "You get",
              "Total",
              "Status",
            ].map((heading) => (
              <th key={heading} scope="col" className="px-3 py-2 font-medium">
                {heading}
              </th>
            ))}
            <th scope="col" className="px-3 py-2">
              <span className="sr-only">Choose</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {item.options.map((option) => (
            <tr key={option.offer_id} className={cn(option.is_chosen && "bg-accent/40")}>
              <th scope="row" className="px-3 py-2 text-left font-normal">
                <span className="block font-medium">{option.provider.display_name}</span>
                <span className="text-xs text-muted-foreground">
                  {option.product_name} {option.package_label}
                  {option.match_type === "alternative" ? " · alternative" : ""}
                </span>
                <span className="mt-1 flex flex-wrap gap-1">
                  {option.is_cheapest ? <Badge variant="secondary">Cheapest total</Badge> : null}
                  {option.is_lowest_unit_price ? (
                    <Badge variant="outline">Lowest unit price</Badge>
                  ) : null}
                  {option.is_selected ? <Badge>Your selection</Badge> : null}
                </span>
              </th>
              <td className="px-3 py-2">
                <PriceTag
                  amount={option.price}
                  currency={option.currency}
                  dataSource={option.data_source}
                />
              </td>
              <td className="px-3 py-2 tabular-nums">
                {option.unit_price && option.unit_price_basis
                  ? formatUnitPrice(option.unit_price, option.unit_price_basis, option.currency)
                  : "—"}
              </td>
              <td className="px-3 py-2 tabular-nums">{option.packs ?? "—"}</td>
              <td className="px-3 py-2 tabular-nums">
                {option.purchased_quantity ?? "—"}
                {option.surplus_quantity && !option.surplus_quantity.startsWith("0 ") ? (
                  <span className="block text-xs text-muted-foreground">
                    {option.surplus_quantity} extra
                  </span>
                ) : null}
              </td>
              <td className="px-3 py-2">
                {option.line_cost ? (
                  <PriceTag
                    amount={option.line_cost}
                    currency={option.currency}
                    dataSource={option.data_source}
                  />
                ) : (
                  "—"
                )}
              </td>
              <td className="px-3 py-2">
                <span title={option.reasons.join(" ")}>{OFFER_STATUS[option.status]}</span>
              </td>
              <td className="px-3 py-2 text-right">
                {option.is_selected ? (
                  <span className="text-xs font-medium text-primary">Selected</span>
                ) : option.status === "valid" ? (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={choosing}
                    onClick={() => onChoose(option)}
                    aria-label={`Choose ${option.provider.display_name} ${option.product_name} ${option.package_label ?? ""} for ${item.name}`}
                  >
                    Choose
                  </Button>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ItemComparisonCard({ item }: { item: ItemComparison }) {
  const choose = useChooseOffer();
  const [expanded, setExpanded] = useState(false);
  const [keptSelection, setKeptSelection] = useState(false);
  const panelId = useId();
  const chosen = item.options.find((o) => o.is_chosen) ?? null;
  const cheapest = item.options.find((o) => o.is_cheapest) ?? null;
  const userPickedPricier =
    item.chosen_by === "user_selection" && cheapest !== null && !cheapest.is_chosen;
  const unselectedDefault = item.chosen_by === "cheapest" && item.selected_offer_id === null;

  function chooseOffer(option: ComparisonOption, message?: string) {
    choose.mutate(
      { itemId: item.item_id, offerId: option.offer_id },
      {
        onSuccess: () =>
          toast.success(
            message ?? `Chose ${option.product_name} at ${option.provider.display_name}`,
          ),
        onError: (failure) => toast.error(describeError(failure)),
      },
    );
  }

  return (
    <li className="space-y-3 rounded-xl border bg-card p-4 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="font-semibold break-words first-letter:uppercase">
            {item.name}
            {item.requested ? (
              <span className="font-normal text-muted-foreground"> · {item.requested.label}</span>
            ) : null}
          </h3>
          <p className="text-xs text-muted-foreground">Your list: “{item.raw_text}”</p>
        </div>
        <Badge variant={item.status === "priced" ? "secondary" : "outline"}>
          {ITEM_STATUS[item.status]}
        </Badge>
      </div>

      {chosen ? (
        <div className="space-y-2">
          <p className="text-sm">
            <span className="text-muted-foreground">
              {item.chosen_by === "user_selection" ? "Your selection:" : "Cheapest valid offer:"}
            </span>{" "}
            <span className="font-medium">
              {chosen.product_name} {chosen.package_label}
            </span>
          </p>
          <ChosenOffer option={chosen} />
        </div>
      ) : item.status !== "completed" ? (
        <p className="text-sm text-muted-foreground">
          {item.status === "not_matched"
            ? "No product matched yet. Use “Find products” on the list first."
            : "No offer can be bought for this item right now (out of stock, a different unit, or only alternatives)."}
        </p>
      ) : null}

      {item.notes.length > 0 ? (
        <ul className="space-y-1 text-xs text-muted-foreground">
          {item.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      ) : null}

      <div className="flex flex-wrap gap-2">
        {userPickedPricier && !keptSelection && cheapest?.line_cost ? (
          <>
            <Button
              size="sm"
              onClick={() => chooseOffer(cheapest, `Switched ${item.name} to the cheapest offer`)}
              disabled={choose.isPending}
            >
              Use cheapest offer (save {formatMoney(item.saving_available ?? "0.00")})
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setKeptSelection(true)}>
              Keep current selection
            </Button>
          </>
        ) : null}
        {unselectedDefault && cheapest ? (
          <Button
            size="sm"
            variant="secondary"
            onClick={() => chooseOffer(cheapest)}
            disabled={choose.isPending}
          >
            Use cheapest offer
          </Button>
        ) : null}
        {item.options.length > 0 ? (
          <Button
            size="sm"
            variant="outline"
            aria-expanded={expanded}
            aria-controls={panelId}
            aria-label={`${expanded ? "Hide" : "View"} alternatives for ${item.name}`}
            onClick={() => setExpanded((open) => !open)}
          >
            {expanded ? (
              <ChevronUp data-icon="inline-start" aria-hidden />
            ) : (
              <ChevronDown data-icon="inline-start" aria-hidden />
            )}
            {expanded ? "Hide" : "View"} alternatives ({item.options.length})
          </Button>
        ) : null}
      </div>

      {expanded ? (
        <div id={panelId}>
          <OptionsTable
            item={item}
            choosing={choose.isPending}
            onChoose={(option) => chooseOffer(option)}
          />
        </div>
      ) : null}
    </li>
  );
}
