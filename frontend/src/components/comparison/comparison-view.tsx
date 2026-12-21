"use client";

import { ArrowLeft, ListPlus, Scale } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";

import { DemoNotice } from "@/components/catalogue/demo-notice";
import { PriceTag } from "@/components/catalogue/price-tag";
import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useListComparison } from "@/hooks/use-comparison";
import { useList } from "@/hooks/use-lists";
import { ApiError, describeError } from "@/lib/api/errors";
import type { ListComparison } from "@/lib/api/types";
import { formatMoney } from "@/lib/format";

import { CheapestCombination, ProviderBaskets } from "./baskets";
import { BudgetPanel } from "./budget-panel";
import { ItemComparisonCard } from "./item-comparison-card";
import { SmartBasketPlanner } from "./smart-basket-planner";

function ComparisonSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading the comparison" className="space-y-6">
      <Skeleton className="h-10 w-72" />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-24 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-40 rounded-xl" />
      <Skeleton className="h-64 rounded-xl" />
    </div>
  );
}

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border bg-card p-4 shadow-xs">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1">{children}</dd>
    </div>
  );
}

function Overview({ comparison }: { comparison: ListComparison }) {
  const plan = comparison.current_plan;
  const best = comparison.provider_baskets.find(
    (b) => b.provider?.code === comparison.cheapest_complete_provider,
  );
  const demo = comparison.contains_demo_prices ? "seed" : "none";
  return (
    <section aria-labelledby="overview-heading" className="space-y-3">
      <h2 id="overview-heading" className="sr-only">
        Overview
      </h2>
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label={plan.status === "complete" ? "Your plan" : "Your plan (incomplete)"}>
          <PriceTag amount={plan.total} currency="INR" dataSource={demo} className="text-xl" />
        </Stat>
        <Stat label="Cheapest single shop">
          {best ? (
            <>
              <PriceTag amount={best.total} currency="INR" dataSource={demo} className="text-xl" />
              <span className="text-xs text-muted-foreground">{best.provider?.display_name}</span>
            </>
          ) : (
            <span className="text-sm">No shop has every item</span>
          )}
        </Stat>
        <Stat label="Cheapest combination">
          <PriceTag
            amount={comparison.mixed_basket.total}
            currency="INR"
            dataSource={comparison.mixed_basket.lines.length > 0 ? demo : "none"}
            className="text-xl"
          />
          <span className="text-xs text-muted-foreground">
            {comparison.mixed_savings !== null
              ? `Saves ${formatMoney(comparison.mixed_savings)} vs one shop`
              : "Savings vs one shop unavailable"}
          </span>
        </Stat>
        <Stat label="Items compared">
          <span className="text-xl font-semibold tabular-nums">{comparison.items_compared}</span>
          <span className="block text-xs text-muted-foreground">
            {comparison.unresolved_count === 0
              ? "All have a valid offer"
              : `${comparison.unresolved_count} unresolved`}
          </span>
        </Stat>
      </dl>
      {comparison.possible_savings !== "0.00" ? (
        <p className="text-sm">
          Switching your selections to the cheapest offers would save{" "}
          <span className="font-semibold text-primary">
            {formatMoney(comparison.possible_savings)}
          </span>
          .
        </p>
      ) : null}
    </section>
  );
}

export function ComparisonView() {
  const { listId } = useParams<{ listId: string }>();
  const [includeAlternatives, setIncludeAlternatives] = useState(false);
  const list = useList(listId);
  const { data, isPending, isError, error, refetch, isRefetching, isPlaceholderData } =
    useListComparison(listId, includeAlternatives);

  if (isPending) return <ComparisonSkeleton />;
  if (isError) {
    const missing = error instanceof ApiError && (error.status === 404 || error.status === 422);
    return missing ? (
      <EmptyState
        icon={ListPlus}
        title="List not found"
        description="It may have been deleted, or the link is wrong."
        action={
          <Button asChild variant="outline">
            <Link href="/lists">Back to my lists</Link>
          </Button>
        }
      />
    ) : (
      <ErrorState
        title="We couldn't compare prices"
        message={describeError(error)}
        onRetry={() => void refetch()}
        retrying={isRefetching}
      />
    );
  }

  return (
    <div className="space-y-8" aria-busy={isPlaceholderData}>
      <Link
        href={`/lists/${listId}`}
        className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <ArrowLeft className="size-4" aria-hidden /> Back to the list
      </Link>
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <h1 className="flex items-center gap-2 text-3xl font-semibold">
            <Scale className="size-7" aria-hidden /> Compare prices
          </h1>
          {list.data ? <p className="text-muted-foreground">{list.data.name}</p> : null}
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={includeAlternatives}
            onChange={(event) => setIncludeAlternatives(event.target.checked)}
          />
          Include alternative products
        </label>
      </header>

      <DemoNotice />
      <p className="text-sm text-muted-foreground">{data.notice}</p>

      {data.items.length === 0 ? (
        <EmptyState
          icon={ListPlus}
          title="Nothing to compare yet"
          description="Add items to the list and use “Find products” to match them to the catalogue."
          action={
            <Button asChild variant="outline">
              <Link href={`/lists/${listId}`}>Go to the list</Link>
            </Button>
          }
        />
      ) : (
        <>
          <Overview comparison={data} />
          <BudgetPanel key={data.budget.budget ?? "none"} listId={listId} budget={data.budget} />
          {!isPlaceholderData ? <SmartBasketPlanner comparison={data} /> : null}
          <section aria-labelledby="items-heading" className="space-y-3">
            <h2 id="items-heading" className="text-lg font-semibold">
              Items
            </h2>
            <ul className="space-y-4" aria-label="Item comparisons">
              {data.items.map((item) => (
                <ItemComparisonCard key={item.item_id} item={item} />
              ))}
            </ul>
          </section>
          <ProviderBaskets comparison={data} />
          <CheapestCombination comparison={data} />
        </>
      )}
    </div>
  );
}
