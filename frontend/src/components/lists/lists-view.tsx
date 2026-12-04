"use client";

import {
  ChevronLeft,
  ChevronRight,
  MoreHorizontal,
  Pencil,
  Plus,
  ShoppingBasket,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { useCreateList, useDeleteList, useLists, useUpdateList } from "@/hooks/use-lists";
import { describeError } from "@/lib/api/errors";
import { LISTS_PAGE_SIZE } from "@/lib/api/lists";
import type { ShoppingList } from "@/lib/api/types";
import { formatMoney, formatShortDate } from "@/lib/format";

import { ConfirmDeleteDialog } from "./confirm-delete-dialog";
import { ListFormDialog } from "./list-form-dialog";

function NewListButton({ size = "lg" }: { size?: "lg" | "xl" }) {
  const createList = useCreateList();
  return (
    <ListFormDialog
      onSubmit={(values) => createList.mutateAsync(values)}
      trigger={
        <Button size={size}>
          <Plus data-icon="inline-start" aria-hidden />
          New list
        </Button>
      }
    />
  );
}

function ListCard({ list }: { list: ShoppingList }) {
  const updateList = useUpdateList(list.id);
  const deleteList = useDeleteList();
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const progress = list.item_count === 0 ? 0 : (list.completed_count / list.item_count) * 100;

  async function handleDelete() {
    try {
      await deleteList.mutateAsync(list.id);
      toast.success(`“${list.name}” deleted`);
    } catch (error) {
      toast.error(describeError(error));
    }
  }

  return (
    <li className="group relative flex flex-col rounded-xl border bg-card p-5 shadow-xs transition-shadow focus-within:ring-3 focus-within:ring-ring/40 hover:shadow-md">
      <div className="flex items-start justify-between gap-3">
        <h2 className="min-w-0 text-base font-semibold">
          {/* The whole card is clickable via this link's ::after overlay. */}
          <Link
            href={`/lists/${list.id}`}
            className="line-clamp-2 outline-none after:absolute after:inset-0 after:rounded-xl"
          >
            {list.name}
          </Link>
        </h2>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              size="icon"
              className="relative z-10 -mt-1 -mr-2"
              aria-label={`Actions for ${list.name}`}
            >
              <MoreHorizontal aria-hidden />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={() => setEditing(true)}>
              <Pencil aria-hidden /> Edit name or budget
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem variant="destructive" onSelect={() => setConfirming(true)}>
              <Trash2 aria-hidden /> Delete list
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      <p className="mt-1 text-sm text-muted-foreground">
        {list.budget ? `Budget ${formatMoney(list.budget, list.currency)}` : "No budget set"}
      </p>

      <div className="mt-auto pt-6">
        <div className="mb-2 flex justify-between text-xs text-muted-foreground">
          <span>
            {list.item_count === 0
              ? "No items yet"
              : `${list.completed_count} of ${list.item_count} purchased`}
          </span>
          <span>Updated {formatShortDate(list.updated_at)}</span>
        </div>
        <Progress
          value={progress}
          aria-label={`${list.completed_count} of ${list.item_count} items purchased`}
        />
      </div>

      <ListFormDialog
        list={list}
        open={editing}
        onOpenChange={setEditing}
        onSubmit={(values) => updateList.mutateAsync(values)}
      />
      <ConfirmDeleteDialog
        open={confirming}
        onOpenChange={setConfirming}
        title={`Delete “${list.name}”?`}
        description={`This permanently deletes the list and its ${list.item_count} item${list.item_count === 1 ? "" : "s"}.`}
        confirmLabel="Delete list"
        onConfirm={() => void handleDelete()}
      />
    </li>
  );
}

function ListsSkeleton() {
  return (
    <ul
      aria-busy="true"
      aria-label="Loading your lists"
      className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
    >
      {Array.from({ length: 6 }, (_, index) => (
        <li key={index}>
          <Skeleton className="h-40 rounded-xl" />
        </li>
      ))}
    </ul>
  );
}

export function ListsView() {
  const [offset, setOffset] = useState(0);
  const { data, isPending, isError, error, refetch, isRefetching, isPlaceholderData } =
    useLists(offset);

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1.5">
          <h1 className="text-3xl font-semibold">My lists</h1>
          <p className="text-muted-foreground">
            Plan a shop, set a budget and tick items off as you buy them.
          </p>
        </div>
        {data && data.total > 0 ? <NewListButton /> : null}
      </div>

      {isPending ? (
        <ListsSkeleton />
      ) : isError ? (
        <ErrorState
          title="We couldn't load your lists"
          message={describeError(error)}
          onRetry={() => void refetch()}
          retrying={isRefetching}
        />
      ) : data.total === 0 ? (
        <EmptyState
          icon={ShoppingBasket}
          title="No shopping lists yet"
          description="Create your first list, then add items one by one or paste a whole list at once."
          action={<NewListButton size="xl" />}
        />
      ) : (
        <>
          <ul
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
            aria-busy={isPlaceholderData || undefined}
          >
            {data.items.map((list) => (
              <ListCard key={list.id} list={list} />
            ))}
          </ul>
          {data.total > LISTS_PAGE_SIZE ? (
            <nav aria-label="Pagination" className="flex items-center justify-between gap-4">
              <p className="text-sm text-muted-foreground">
                {offset + 1}–{Math.min(offset + LISTS_PAGE_SIZE, data.total)} of {data.total}
              </p>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - LISTS_PAGE_SIZE))}
                >
                  <ChevronLeft aria-hidden /> Previous
                </Button>
                <Button
                  variant="outline"
                  disabled={offset + LISTS_PAGE_SIZE >= data.total}
                  onClick={() => setOffset(offset + LISTS_PAGE_SIZE)}
                >
                  Next <ChevronRight aria-hidden />
                </Button>
              </div>
            </nav>
          ) : null}
        </>
      )}
    </div>
  );
}
