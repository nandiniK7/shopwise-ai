"use client";

import { CircleCheck, SearchX } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PriceTag } from "@/components/catalogue/price-tag";
import { Button } from "@/components/ui/button";
import { useSelectOffer } from "@/hooks/use-matching";
import { describeError } from "@/lib/api/errors";
import type { ItemMatches, ShoppingListItem } from "@/lib/api/types";

import { ItemMatchDialog } from "./item-match-dialog";

interface ItemMatchSummaryProps {
  listId: string;
  item: ShoppingListItem;
  result: ItemMatches | undefined;
}

/**
 * One line under an item: the chosen offer, else the best match, else why nothing
 * matched. Opens the full comparison dialog.
 */
export function ItemMatchSummary({ listId, item, result }: ItemMatchSummaryProps) {
  const [open, setOpen] = useState(false);
  const clear = useSelectOffer(listId);
  const selected = item.selected_offer;
  const best = result?.manual[0] ?? result?.exact[0] ?? result?.alternatives[0];
  const status = result?.status ?? "not_computed";

  if (!selected && status === "not_computed") return null;
  const openLabel = selected ? "Change" : best ? "Compare & choose" : "Search catalogue";

  let body;
  if (selected) {
    body = (
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1">
        <span className="inline-flex items-center gap-1.5 text-sm font-medium">
          <CircleCheck className="size-4 text-primary" aria-hidden />
          <span className="sr-only">Selected:</span>
          {selected.product_name} {selected.package_label}
          <span className="font-normal text-muted-foreground">
            at {selected.provider_display_name}
          </span>
        </span>
        <PriceTag
          amount={selected.price}
          currency={selected.currency}
          unitPrice={selected.unit_price}
          unitPriceBasis={selected.unit_price_basis}
          dataSource={selected.data_source}
        />
      </div>
    );
  } else if (best) {
    const exact = best.match_type !== "alternative";
    body = (
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <span>
          <span className="text-muted-foreground">
            {exact ? "Best match:" : "Closest alternative:"}
          </span>{" "}
          <span className="font-medium">
            {best.product.name} {best.product.package.label}
          </span>
        </span>
        {best.product.lowest_price ? (
          <PriceTag
            prefix="from"
            amount={best.product.lowest_price.amount}
            currency={best.product.lowest_price.currency}
            unitPrice={best.product.lowest_price.unit_price}
            unitPriceBasis={best.product.lowest_price.unit_price_basis}
            dataSource={best.product.data_source}
          />
        ) : null}
      </div>
    );
  } else {
    body = (
      <p className="inline-flex flex-1 items-center gap-1.5 text-sm text-muted-foreground">
        <SearchX className="size-4" aria-hidden /> No matching product found
      </p>
    );
  }

  return (
    <div className="mt-2 flex flex-wrap items-center gap-2 rounded-lg bg-muted/40 px-3 py-2">
      {body}
      <div className="flex gap-1">
        <Button
          size="sm"
          variant="outline"
          onClick={() => setOpen(true)}
          aria-label={`${openLabel} for ${item.name}`}
        >
          {openLabel}
        </Button>
        {selected ? (
          <Button
            size="sm"
            variant="ghost"
            disabled={clear.isPending}
            onClick={() =>
              clear.mutate(
                { itemId: item.id, offerId: null },
                { onError: (error) => toast.error(describeError(error)) },
              )
            }
            aria-label={`Clear selection for ${item.name}`}
          >
            Clear
          </Button>
        ) : null}
      </div>
      {open ? (
        <ItemMatchDialog
          listId={listId}
          item={item}
          result={result}
          open={open}
          onOpenChange={setOpen}
        />
      ) : null}
    </div>
  );
}
