"use client";

import {
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  CheckCheck,
  ListChecks,
  Mail,
  PackageSearch,
  ScanLine,
  ShieldCheck,
  ShoppingBasket,
} from "lucide-react";
import Link from "next/link";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { ListFormDialog } from "@/components/lists/list-form-dialog";
import { useCurrentUser } from "@/hooks/use-auth";
import { useCreateList, useLists } from "@/hooks/use-lists";
import { describeError } from "@/lib/api/errors";
import type { ShoppingList, UserResponse } from "@/lib/api/types";
import { formatMoney, formatShortDate } from "@/lib/format";

const memberSince = new Intl.DateTimeFormat("en-IN", { dateStyle: "long" });
const RECENT_COUNT = 4;

function greeting(hour: number): string {
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

function DashboardSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading your dashboard" className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        <Skeleton className="h-9 w-72" />
        <Skeleton className="h-5 w-96 max-w-full" />
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        {Array.from({ length: 3 }, (_, index) => (
          <Skeleton key={index} className="h-28 rounded-2xl" />
        ))}
      </div>
      <Skeleton className="h-80 rounded-2xl" />
    </div>
  );
}

function SnapshotCard({
  icon: Icon,
  label,
  value,
  detail,
}: {
  icon: typeof ListChecks;
  label: string;
  value: number;
  detail: string;
}) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4 pb-3">
        <div className="flex flex-col gap-1">
          <CardDescription>{label}</CardDescription>
          <CardTitle className="text-3xl tabular-nums">{value}</CardTitle>
        </div>
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
          <Icon aria-hidden />
        </span>
      </CardHeader>
      <CardContent className="text-sm text-muted-foreground">{detail}</CardContent>
    </Card>
  );
}

function RecentLists({ lists }: { lists: ShoppingList[] }) {
  const recent = lists.slice(0, RECENT_COUNT);

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <CardTitle>Recently updated</CardTitle>
          <CardDescription>Your latest plans, with progress and budgets in view.</CardDescription>
        </div>
        {lists.length > 0 ? (
          <Button asChild variant="outline" size="sm">
            <Link href="/lists">
              All lists
              <ArrowRight data-icon="inline-end" aria-hidden />
            </Link>
          </Button>
        ) : null}
      </CardHeader>
      <CardContent>
        {recent.length === 0 ? (
          <EmptyState
            icon={ShoppingBasket}
            title="Your first list starts here"
            description="Create a list, add items, or paste a note and review the suggestions before saving."
            action={
              <Button asChild variant="outline">
                <Link href="/lists">
                  <ListChecks data-icon="inline-start" aria-hidden />
                  Open my lists
                </Link>
              </Button>
            }
          />
        ) : (
          <ul className="flex flex-col gap-3">
            {recent.map((list) => {
              const progress =
                list.item_count === 0 ? 0 : (list.completed_count / list.item_count) * 100;
              return (
                <li key={list.id}>
                  <Link
                    href={`/lists/${list.id}`}
                    className="group flex flex-col gap-3 rounded-xl border bg-background p-4 transition-colors outline-none hover:bg-muted/40 focus-visible:ring-3 focus-visible:ring-ring/50 sm:px-5"
                  >
                    <span className="flex items-start justify-between gap-4">
                      <span className="min-w-0">
                        <span className="block truncate font-semibold group-hover:text-primary">
                          {list.name}
                        </span>
                        <span className="mt-1 block text-sm text-muted-foreground">
                          {list.item_count === 0
                            ? "Ready for your first item"
                            : `${list.completed_count} of ${list.item_count} items picked up`}
                        </span>
                      </span>
                      <ArrowUpRight
                        className="mt-0.5 size-4 shrink-0 text-muted-foreground"
                        aria-hidden
                      />
                    </span>
                    <span className="flex items-center gap-3">
                      <Progress
                        value={progress}
                        aria-label={`${list.completed_count} of ${list.item_count} items picked up`}
                        className="flex-1"
                      />
                      <span className="shrink-0 text-xs text-muted-foreground tabular-nums">
                        {list.item_count === 0 ? "New" : `${Math.round(progress)}%`}
                      </span>
                    </span>
                    <span className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                      <span>Updated {formatShortDate(list.updated_at)}</span>
                      <Badge variant={list.budget ? "secondary" : "outline"}>
                        {list.budget
                          ? `Budget ${formatMoney(list.budget, list.currency)}`
                          : "No budget"}
                      </Badge>
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function QuickActions() {
  const actions = [
    {
      href: "/lists",
      icon: ListChecks,
      title: "Work on a shopping list",
      description: "Add items, paste a note, or open a list to scan a photo.",
    },
    {
      href: "/products",
      icon: PackageSearch,
      title: "Explore the catalogue",
      description: "Search products and inspect pack sizes and demo offers.",
    },
    {
      href: "/lists",
      icon: ScanLine,
      title: "Match and compare",
      description: "Choose a list to match products, compare baskets, and review its budget.",
    },
  ] as const;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Pick up where you left off</CardTitle>
        <CardDescription>Useful next steps for your shop.</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="flex flex-col divide-y">
          {actions.map(({ href, icon: Icon, title, description }) => (
            <li key={title}>
              <Link
                href={href}
                className="group flex items-start gap-3 py-4 outline-none first:pt-0 last:pb-0 focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground">
                  <Icon className="size-4" aria-hidden />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-1 font-medium group-hover:text-primary">
                    {title}
                    <ArrowUpRight
                      className="size-3.5 opacity-0 transition-opacity group-hover:opacity-100"
                      aria-hidden
                    />
                  </span>
                  <span className="mt-1 block text-sm leading-relaxed text-muted-foreground">
                    {description}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

function AccountCard({ user }: { user: UserResponse }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Your account</CardTitle>
        <CardDescription>Profile details from ShopWise.</CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="flex flex-col gap-4 text-sm">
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
  const userQuery = useCurrentUser();
  const listsQuery = useLists();
  const createList = useCreateList();

  if (userQuery.isPending || listsQuery.isPending) return <DashboardSkeleton />;
  if (userQuery.isError || !userQuery.data) {
    return (
      <ErrorState
        title="We couldn't load your dashboard"
        message={
          userQuery.error
            ? describeError(userQuery.error)
            : "Your account details aren't available."
        }
        onRetry={() => void userQuery.refetch()}
        retrying={userQuery.isRefetching}
      />
    );
  }

  const user = userQuery.data;
  const listPage = listsQuery.data;
  const visibleLists = listPage?.items ?? [];
  const firstName = user.display_name?.trim().split(/\s+/)[0];
  const remainingItems = visibleLists.reduce(
    (total, list) => total + Math.max(0, list.item_count - list.completed_count),
    0,
  );
  const activeLists = visibleLists.filter((list) => list.completed_count < list.item_count).length;
  const visibleScope =
    listPage && listPage.total > visibleLists.length
      ? `Across your ${visibleLists.length} latest lists`
      : `Across ${visibleLists.length} ${visibleLists.length === 1 ? "list" : "lists"}`;

  return (
    <div className="flex flex-col gap-8 sm:gap-10">
      <section
        aria-labelledby="dashboard-heading"
        className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between"
      >
        <div className="flex flex-col gap-2">
          <p className="text-sm font-medium text-primary">Your shopping, in one place</p>
          <h1 id="dashboard-heading" className="text-3xl font-semibold sm:text-4xl">
            <span suppressHydrationWarning>{greeting(new Date().getHours())}</span>
            {firstName ? `, ${firstName}` : ""}
          </h1>
          <p className="max-w-2xl leading-relaxed text-pretty text-muted-foreground">
            Make a list, find matching products, and compare the choices that fit your shop.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <ListFormDialog
            onSubmit={(values) => createList.mutateAsync(values)}
            trigger={
              <Button size="lg">
                <ListChecks data-icon="inline-start" aria-hidden />
                New shopping list
              </Button>
            }
          />
          <Button asChild size="lg" variant="outline">
            <Link href="/products">
              <PackageSearch data-icon="inline-start" aria-hidden />
              Browse products
            </Link>
          </Button>
        </div>
      </section>

      {listsQuery.isError ? (
        <ErrorState
          title="We couldn't load your shopping lists"
          message={describeError(listsQuery.error)}
          onRetry={() => void listsQuery.refetch()}
          retrying={listsQuery.isRefetching}
        />
      ) : null}

      {listPage ? (
        <section aria-label="Shopping overview" className="grid gap-4 sm:grid-cols-3">
          <SnapshotCard
            icon={ListChecks}
            label="Saved lists"
            value={listPage.total}
            detail="All your shopping plans"
          />
          <SnapshotCard
            icon={ShoppingBasket}
            label="Items still to pick up"
            value={remainingItems}
            detail={visibleScope}
          />
          <SnapshotCard
            icon={CheckCheck}
            label="Lists in progress"
            value={activeLists}
            detail={visibleScope}
          />
        </section>
      ) : null}

      <div className="grid items-start gap-6 lg:grid-cols-[1.35fr_0.85fr]">
        {listPage ? <RecentLists lists={visibleLists} /> : null}
        <div className="flex flex-col gap-6">
          <QuickActions />
          <AccountCard user={user} />
        </div>
      </div>
    </div>
  );
}
