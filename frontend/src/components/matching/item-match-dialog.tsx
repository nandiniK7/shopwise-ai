"use client";

import { toast } from "sonner";

import { DemoNotice } from "@/components/catalogue/demo-notice";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useManualMatch, useSelectOffer } from "@/hooks/use-matching";
import { describeError } from "@/lib/api/errors";
import type { ItemMatches, Offer, ProductMatch, ShoppingListItem } from "@/lib/api/types";
import { formatQuantity } from "@/lib/format";

import { MatchCard } from "./match-card";
import { ProductPicker } from "./product-picker";
import { UNMATCHED_MESSAGES } from "./unmatched";

interface ItemMatchDialogProps {
  listId: string;
  item: ShoppingListItem;
  result: ItemMatches | undefined;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/** Ranked matches, alternatives and manual search for one item. */
export function ItemMatchDialog({
  listId,
  item,
  result,
  open,
  onOpenChange,
}: ItemMatchDialogProps) {
  const selectOffer = useSelectOffer(listId);
  const manualMatch = useManualMatch(listId);
  const quantity = formatQuantity(item.quantity, item.unit);
  const reason = result?.status === "unmatched" ? result.unmatched_reason : null;

  function onSelect(offer: Offer, match: ProductMatch) {
    selectOffer.mutate(
      { itemId: item.id, offerId: offer.id },
      {
        onSuccess: () => {
          toast.success(`Selected ${match.product.name} at ${offer.provider.display_name}`);
          onOpenChange(false);
        },
        onError: (error) => toast.error(describeError(error)),
      },
    );
  }

  const sections: [string, ProductMatch[]][] = result
    ? [
        ["Your picks", result.manual],
        ["Best matches", result.exact],
        ["Alternatives", result.alternatives],
      ]
    : [];

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>
            Products for “{item.name}
            {quantity ? ` ${quantity}` : ""}”
          </DialogTitle>
          <DialogDescription>
            Your list says “{item.raw_text}”{item.brand ? ` (brand: ${item.brand})` : ""}. Pick the
            offer you want; your original text is never changed.
          </DialogDescription>
        </DialogHeader>
        <DemoNotice />
        {reason ? (
          <p role="status" className="rounded-lg bg-muted px-3 py-2 text-sm">
            {UNMATCHED_MESSAGES[reason]}
          </p>
        ) : null}
        {sections
          .filter(([, matches]) => matches.length > 0)
          .map(([title, matches]) => (
            <section key={title} aria-label={title} className="space-y-3">
              <h3 className="text-sm font-semibold">{title}</h3>
              {matches.map((match) => (
                <MatchCard
                  key={match.id}
                  match={match}
                  selectedOfferId={item.selected_offer_id}
                  selecting={selectOffer.isPending}
                  onSelect={(offer) => onSelect(offer, match)}
                />
              ))}
            </section>
          ))}
        <section aria-label="Choose a product yourself" className="space-y-2 border-t pt-4">
          <h3 className="text-sm font-semibold">Not what you want? Choose a product yourself</h3>
          <ProductPicker
            initialQuery={[item.brand, item.name].filter(Boolean).join(" ")}
            picking={manualMatch.isPending}
            onPick={(product) =>
              manualMatch.mutate(
                { itemId: item.id, productId: product.id },
                {
                  onSuccess: () =>
                    toast.success(`Added ${product.name} ${product.package.label} to your picks`),
                  onError: (error) => toast.error(describeError(error)),
                },
              )
            }
          />
        </section>
      </DialogContent>
    </Dialog>
  );
}
