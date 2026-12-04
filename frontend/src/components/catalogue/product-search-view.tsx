"use client";

import { PackageSearch, Search } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useCategories, useProducts } from "@/hooks/use-catalogue";
import { PRODUCTS_PAGE_SIZE, productQueryString, type ProductQuery } from "@/lib/api/catalogue";
import { describeError } from "@/lib/api/errors";
import type { ProductSort } from "@/lib/api/types";

import { DemoNotice } from "./demo-notice";
import { ProductCard } from "./product-card";

const SORTS: { value: ProductSort | ""; label: string }[] = [
  { value: "", label: "Best match" },
  { value: "price_asc", label: "Price: low to high" },
  { value: "unit_price_asc", label: "Unit price (per kg / l / pc)" },
  { value: "name", label: "Name" },
];

const SELECT_CLASS =
  "h-9 rounded-lg border border-input bg-transparent px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30";

/** URL search params -> API query. The URL is the single source of truth. */
export function queryFromParams(params: URLSearchParams): ProductQuery {
  const sort = params.get("sort");
  const offset = Number.parseInt(params.get("offset") ?? "0", 10);
  return {
    q: params.get("q") ?? undefined,
    category: params.get("category") ?? undefined,
    sort: SORTS.some((s) => s.value === sort && sort) ? (sort as ProductSort) : undefined,
    in_stock: params.get("in_stock") === "true" ? true : undefined,
    offset: Number.isFinite(offset) && offset > 0 ? offset : undefined,
  };
}

export function ProductSearchView() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const query = queryFromParams(new URLSearchParams(params.toString()));
  const [text, setText] = useState(query.q ?? "");
  const categories = useCategories();
  const { data, isPending, isError, error, refetch, isRefetching, isPlaceholderData } =
    useProducts(query);

  function navigate(next: ProductQuery) {
    const qs = productQueryString(next);
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }

  function onSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    navigate({ ...query, q: text.trim() || undefined, offset: undefined });
  }

  const offset = query.offset ?? 0;

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-3xl font-semibold">Products</h1>
        <p className="text-muted-foreground">
          Search the catalogue by name or brand, even with spelling mistakes.
        </p>
      </header>

      <DemoNotice />

      <form role="search" onSubmit={onSearch} className="flex flex-col gap-3 sm:flex-row">
        <label htmlFor="product-search" className="sr-only">
          Search products
        </label>
        <Input
          id="product-search"
          type="search"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="e.g. ashirvad atta, toor dal, amul butter"
          maxLength={100}
          className="sm:flex-1"
        />
        <Button type="submit">
          <Search data-icon="inline-start" aria-hidden /> Search
        </Button>
      </form>

      <div className="flex flex-wrap items-center gap-3 text-sm">
        <label className="flex items-center gap-2">
          <span className="text-muted-foreground">Category</span>
          <select
            className={SELECT_CLASS}
            value={query.category ?? ""}
            onChange={(e) =>
              navigate({ ...query, category: e.target.value || undefined, offset: undefined })
            }
          >
            <option value="">All categories</option>
            {categories.data?.items.map((parent) => (
              <optgroup key={parent.id} label={parent.name}>
                <option value={parent.slug}>All {parent.name}</option>
                {parent.children.map((child) => (
                  <option key={child.id} value={child.slug}>
                    {child.name}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2">
          <span className="text-muted-foreground">Sort</span>
          <select
            className={SELECT_CLASS}
            value={query.sort ?? ""}
            onChange={(e) =>
              navigate({
                ...query,
                sort: (e.target.value || undefined) as ProductSort | undefined,
                offset: undefined,
              })
            }
          >
            {SORTS.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={query.in_stock === true}
            onChange={(e) =>
              navigate({ ...query, in_stock: e.target.checked || undefined, offset: undefined })
            }
          />
          In stock only
        </label>
      </div>

      {isPending ? (
        <div
          aria-busy="true"
          aria-label="Loading products"
          className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
        >
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-32 rounded-xl" />
          ))}
        </div>
      ) : isError ? (
        <ErrorState
          title="We couldn't load products"
          message={describeError(error)}
          onRetry={() => void refetch()}
          retrying={isRefetching}
        />
      ) : data.items.length === 0 ? (
        <EmptyState
          icon={PackageSearch}
          title="No products found"
          description="Try a shorter search, another spelling, or a different category."
        />
      ) : (
        <section aria-label="Search results" aria-busy={isPlaceholderData} className="space-y-4">
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {data.total} product{data.total === 1 ? "" : "s"}
            {query.q ? ` for “${query.q}”` : ""}
          </p>
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {data.items.map((product) => (
              <ProductCard key={product.id} product={product} />
            ))}
          </ul>
          {data.total > PRODUCTS_PAGE_SIZE ? (
            <nav aria-label="Pages" className="flex items-center justify-between gap-3 text-sm">
              <span className="text-muted-foreground">
                {offset + 1}–{Math.min(offset + PRODUCTS_PAGE_SIZE, data.total)} of {data.total}
              </span>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={offset === 0}
                  onClick={() =>
                    navigate({
                      ...query,
                      offset: Math.max(0, offset - PRODUCTS_PAGE_SIZE) || undefined,
                    })
                  }
                >
                  Previous
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={offset + PRODUCTS_PAGE_SIZE >= data.total}
                  onClick={() => navigate({ ...query, offset: offset + PRODUCTS_PAGE_SIZE })}
                >
                  Next
                </Button>
              </div>
            </nav>
          ) : null}
        </section>
      )}
    </div>
  );
}
