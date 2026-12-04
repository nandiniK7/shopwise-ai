"use client";

import {
  ArrowRight,
  CalendarDays,
  ListChecks,
  Mail,
  ShieldCheck,
  ShoppingBasket,
} from "lucide-react";
import Link from "next/link";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrentUser } from "@/hooks/use-auth";
import { useLists } from "@/hooks/use-lists";
import { describeError } from "@/lib/api/errors";
import type { UserResponse } from "@/lib/api/types";
import { formatMoney } from "@/lib/format";

const memberSince = new Intl.DateTimeFormat("en-IN", { dateStyle: "long" });
const RECENT_COUNT = 3;

/** The three most recently updated lists, from GET /api/v1/lists. */
function RecentLists() {
  const { data, isPending, isError, error, refetch, isRefetching } = useLists();
  const recent = data?.items.slice(0, RECENT_COUNT) ?? [];

  return (
    <Card className="lg:col-span-2">
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div className="space-y-1.5">
          <CardTitle>My lists</CardTitle>
          <CardDescription>Your most recently updated shopping lists.</CardDescription>
        </div>
        {data && data.total > 0 ? (
          <Button asChild variant="outline" size="sm">
            <Link href="/lists">
              View all{data.total > RECENT_COUNT ? ` (${data.total})` : ""}
              <ArrowRight data-icon="inline-end" aria-hidden />
            </Link>
          </Button>
        ) : null}
      </CardHeader>
      <CardContent>
        {isPending ? (
          <div aria-busy="true" aria-label="Loading your lists" className="space-y-2">
            {Array.from({ length: RECENT_COUNT }, (_, index) => (
              <Skeleton key={index} className="h-14 rounded-lg" />
            ))}
          </div>
        ) : isError ? (
          <ErrorState
            title="We couldn't load your lists"
            message={describeError(error)}
            onRetry={() => void refetch()}
            retrying={isRefetching}
          />
        ) : recent.length === 0 ? (
          <EmptyState
            icon={ShoppingBasket}
            title="No shopping lists yet"
            description="Create a list, then add items or paste a whole list and review it before saving."
            action={
              <Button asChild>
                <Link href="/lists">
                  <ListChecks aria-hidden />
                  Create a list
                </Link>
              </Button>
            }
          />
        ) : (
          <ul className="divide-y rounded-lg border">
            {recent.map((list) => (
              <li key={list.id}>
                <Link
                  href={`/lists/${list.id}`}
                  className="flex items-center justify-between gap-4 px-4 py-3 outline-none hover:bg-muted/50 focus-visible:ring-3 focus-visible:ring-ring/50"
                >
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{list.name}</span>
                    <span className="text-xs text-muted-foreground">
                      {list.completed_count} of {list.item_count} purchased
                    </span>
                  </span>
                  <Badge variant={list.budget ? "secondary" : "outline"}>
                    {list.budget ? formatMoney(list.budget, list.currency) : "No budget"}
                  </Badge>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function greeting(hour: number): string {
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

function DashboardSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading your dashboard" className="space-y-8">
      <div className="space-y-3">
        <Skeleton className="h-9 w-72" />
        <Skeleton className="h-5 w-96 max-w-full" />
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <Skeleton className="h-64 rounded-xl lg:col-span-2" />
        <Skeleton className="h-64 rounded-xl" />
      </div>
    </div>
  );
}

function AccountCard({ user }: { user: UserResponse }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Your account</CardTitle>
        <CardDescription>Details from your ShopWise profile.</CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="space-y-4 text-sm">
          <div className="flex items-start gap-3">
            <Mail className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
            <div className="min-w-0">
              <dt className="text-muted-foreground">Email</dt>
              <dd className="truncate font-medium">{user.email}</dd>
            </div>
          </div>
          <div className="flex items-start gap-3">
            <CalendarDays className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
            <div>
              <dt className="text-muted-foreground">Member since</dt>
              <dd className="font-medium">
                <time dateTime={user.created_at}>
                  {memberSince.format(new Date(user.created_at))}
                </time>
              </dd>
            </div>
          </div>
          <div className="flex items-start gap-3">
            <ShieldCheck className="mt-0.5 size-4 shrink-0 text-success" aria-hidden />
            <div>
              <dt className="text-muted-foreground">Session</dt>
              <dd className="font-medium">Signed in on this device</dd>
            </div>
          </div>
        </dl>
      </CardContent>
    </Card>
  );
}

export function DashboardView() {
  const { data: user, isPending, isError, error, refetch, isRefetching } = useCurrentUser();

  if (isPending) return <DashboardSkeleton />;
  if (isError) {
    return (
      <ErrorState
        title="We couldn't load your dashboard"
        message={describeError(error)}
        onRetry={() => void refetch()}
        retrying={isRefetching}
      />
    );
  }

  const firstName = user.display_name?.split(/\s+/)[0];
  return (
    <div className="space-y-8">
      <section aria-labelledby="dashboard-heading" className="space-y-2">
        <h1 id="dashboard-heading" className="text-3xl font-semibold sm:text-4xl">
          <span suppressHydrationWarning>{greeting(new Date().getHours())}</span>
          {firstName ? `, ${firstName}` : ""}
        </h1>
        <p className="max-w-2xl text-pretty text-muted-foreground">
          This is your ShopWise home. Your shopping lists, price comparisons and budgets will live
          here.
        </p>
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <RecentLists />
        <AccountCard user={user} />
      </div>
    </div>
  );
}
