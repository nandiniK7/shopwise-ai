import { formatMoney, formatUnitPrice } from "@/lib/format";
import { cn } from "@/lib/utils";

import { DemoDataBadge } from "./demo-data-badge";

interface PriceTagProps {
  amount: string;
  currency: string;
  unitPrice?: string | null;
  unitPriceBasis?: string | null;
  mrp?: string | null;
  dataSource: string;
  /** "from ₹47.00" for a product's lowest price across shops. */
  prefix?: string;
  className?: string;
}

/**
 * A price exactly as the API sent it (decimal strings, no client arithmetic),
 * with its unit price and, for seed data, the "Demo price" badge — every
 * illustrative price in the UI goes through here.
 */
export function PriceTag({
  amount,
  currency,
  unitPrice,
  unitPriceBasis,
  mrp,
  dataSource,
  prefix,
  className,
}: PriceTagProps) {
  const showMrp = mrp != null && mrp !== amount;
  return (
    <div className={cn("flex flex-col items-start gap-1", className)}>
      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <span className="font-semibold tabular-nums">
          {prefix ? <span className="font-normal text-muted-foreground">{prefix} </span> : null}
          {formatMoney(amount, currency)}
        </span>
        {showMrp ? (
          <span className="text-xs text-muted-foreground tabular-nums">
            MRP <s>{formatMoney(mrp, currency)}</s>
          </span>
        ) : null}
        {dataSource === "seed" ? <DemoDataBadge /> : null}
      </div>
      {unitPrice && unitPriceBasis ? (
        <span className="text-xs text-muted-foreground tabular-nums">
          {formatUnitPrice(unitPrice, unitPriceBasis, currency)}
        </span>
      ) : null}
    </div>
  );
}
