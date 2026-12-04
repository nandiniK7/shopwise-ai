import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import type { Product } from "@/lib/api/types";

import { PriceTag } from "./price-tag";

export function ProductCard({ product }: { product: Product }) {
  const price = product.lowest_price;
  return (
    <li className="flex flex-col gap-3 rounded-xl border bg-card p-4 shadow-xs">
      <div className="min-w-0 space-y-1">
        <Link
          href={`/products/${product.id}`}
          className="font-medium break-words outline-none hover:underline focus-visible:underline"
        >
          {product.name}
        </Link>
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
          <span>{product.package.label}</span>
          {product.variant ? <Badge variant="outline">{product.variant}</Badge> : null}
          <span aria-hidden>·</span>
          <span>{product.category.name}</span>
        </div>
      </div>
      <div className="mt-auto">
        {price ? (
          <PriceTag
            prefix="from"
            amount={price.amount}
            currency={price.currency}
            unitPrice={price.unit_price}
            unitPriceBasis={price.unit_price_basis}
            dataSource={product.data_source}
          />
        ) : (
          <span className="text-sm text-muted-foreground">No offers</span>
        )}
      </div>
    </li>
  );
}
