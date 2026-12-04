"use client";

import { Search } from "lucide-react";
import { useState, type FormEvent } from "react";

import { PriceTag } from "@/components/catalogue/price-tag";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { useProducts } from "@/hooks/use-catalogue";
import { describeError } from "@/lib/api/errors";
import type { Product } from "@/lib/api/types";

interface ProductPickerProps {
  initialQuery: string;
  onPick: (product: Product) => void;
  picking: boolean;
}

/** Manual selection: search the catalogue and choose a product for the item. */
export function ProductPicker({ initialQuery, onPick, picking }: ProductPickerProps) {
  const [text, setText] = useState(initialQuery);
  const [query, setQuery] = useState<string | null>(null);
  const results = useProducts({ q: query ?? undefined, limit: 8 }, { enabled: query !== null });

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const q = text.trim();
    if (q) setQuery(q);
  }

  return (
    <section aria-label="Search the catalogue" className="space-y-3">
      <form role="search" onSubmit={onSubmit} className="flex gap-2">
        <label htmlFor="picker-search" className="sr-only">
          Search the catalogue
        </label>
        <Input
          id="picker-search"
          type="search"
          value={text}
          maxLength={100}
          onChange={(event) => setText(event.target.value)}
          placeholder="Search by product or brand"
        />
        <Button type="submit" variant="outline">
          <Search data-icon="inline-start" aria-hidden /> Search
        </Button>
      </form>
      {query === null ? null : results.isPending ? (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner /> Searching…
        </p>
      ) : results.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {describeError(results.error)}
        </p>
      ) : results.data.items.length === 0 ? (
        <p className="text-sm text-muted-foreground">No products found for “{query}”.</p>
      ) : (
        <ul className="divide-y rounded-lg border" aria-label="Catalogue results">
          {results.data.items.map((product) => (
            <li key={product.id} className="flex items-center justify-between gap-3 px-3 py-2">
              <div className="min-w-0">
                <p className="text-sm font-medium break-words">{product.name}</p>
                <p className="text-xs text-muted-foreground">{product.package.label}</p>
                {product.lowest_price ? (
                  <PriceTag
                    className="mt-1"
                    prefix="from"
                    amount={product.lowest_price.amount}
                    currency={product.lowest_price.currency}
                    unitPrice={product.lowest_price.unit_price}
                    unitPriceBasis={product.lowest_price.unit_price_basis}
                    dataSource={product.data_source}
                  />
                ) : null}
              </div>
              <Button
                size="sm"
                variant="secondary"
                disabled={picking}
                onClick={() => onPick(product)}
                aria-label={`Use ${product.name} ${product.package.label}`}
              >
                Use this
              </Button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
