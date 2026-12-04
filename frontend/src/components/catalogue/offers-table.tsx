import { Check } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Offer } from "@/lib/api/types";
import { cn } from "@/lib/utils";

import { PriceTag } from "./price-tag";

interface OffersTableProps {
  offers: Offer[];
  /** Shown as the table caption (screen readers announce it). */
  caption: string;
  selectedOfferId?: string | null;
  /** When given, each offer gets a "Select" button. */
  onSelect?: (offer: Offer) => void;
  selecting?: boolean;
  className?: string;
}

/** Offers for one product, cheapest first (the API's order). */
export function OffersTable({
  offers,
  caption,
  selectedOfferId,
  onSelect,
  selecting = false,
  className,
}: OffersTableProps) {
  if (offers.length === 0) {
    return <p className="text-sm text-muted-foreground">No shop lists this product.</p>;
  }
  return (
    <div className={cn("overflow-x-auto rounded-lg border", className)}>
      <table className="w-full text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">
              Shop
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Price
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Stock
            </th>
            {onSelect ? (
              <th scope="col" className="px-3 py-2 font-medium">
                <span className="sr-only">Choose</span>
              </th>
            ) : null}
          </tr>
        </thead>
        <tbody className="divide-y">
          {offers.map((offer) => {
            const selected = offer.id === selectedOfferId;
            const inStock = offer.availability === "in_stock";
            return (
              <tr key={offer.id} className={cn(selected && "bg-accent/40")}>
                <th scope="row" className="px-3 py-2 text-left font-medium">
                  {offer.provider.display_name}
                </th>
                <td className="px-3 py-2">
                  <PriceTag
                    amount={offer.price}
                    currency={offer.currency}
                    mrp={offer.mrp}
                    unitPrice={offer.unit_price}
                    unitPriceBasis={offer.unit_price_basis}
                    dataSource={offer.data_source}
                  />
                </td>
                <td className="px-3 py-2">
                  <Badge variant={inStock ? "secondary" : "outline"}>
                    {inStock ? "In stock" : "Out of stock"}
                  </Badge>
                </td>
                {onSelect ? (
                  <td className="px-3 py-2 text-right">
                    {selected ? (
                      <span className="inline-flex items-center gap-1 text-sm font-medium text-primary">
                        <Check className="size-4" aria-hidden /> Selected
                      </span>
                    ) : (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={selecting}
                        onClick={() => onSelect(offer)}
                        aria-label={`Select ${offer.provider.display_name} at ${offer.price}`}
                      >
                        Select
                      </Button>
                    )}
                  </td>
                ) : null}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
