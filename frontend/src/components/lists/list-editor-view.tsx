"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ListPlus,
  PackageSearch,
  Pencil,
  Scale,
  ScanText,
  Trash2,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { ItemMatchSummary } from "@/components/matching/item-match-summary";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import {
  useDeleteItem,
  useDeleteList,
  useList,
  useUpdateItem,
  useUpdateList,
} from "@/hooks/use-lists";
import { useListMatches, useMatchList } from "@/hooks/use-matching";
import { ApiError, describeError } from "@/lib/api/errors";
import { queryKeys } from "@/lib/api/query-keys";
import { formatMoney } from "@/lib/format";

import { AddItemForm } from "./add-item-form";
import { ConfirmDeleteDialog } from "./confirm-delete-dialog";
import { ItemRow } from "./item-row";
import { ListFormDialog } from "./list-form-dialog";
import { PasteTextDialog } from "./paste-text-dialog";

function EditorSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading the list" className="space-y-6">
      <Skeleton className="h-5 w-24" />
      <Skeleton className="h-10 w-72" />
      <Skeleton className="h-14 rounded-xl" />
      <Skeleton className="h-64 rounded-xl" />
    </div>
  );
}

export function ListEditorView() {
  const { listId } = useParams<{ listId: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data: list, isPending, isError, error, refetch, isRefetching } = useList(listId);
  const updateList = useUpdateList(listId);
  const deleteList = useDeleteList();
  const updateItem = useUpdateItem(listId);
  const deleteItem = useDeleteItem(listId);
  const [editingList, setEditingList] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const matchList = useMatchList(listId);
  // Stored matches are only requested once something in the list has been matched.
  const anyMatched = Boolean(
    list?.items.some((item) => item.matched_at !== null || item.selected_offer_id !== null),
  );
  const matches = useListMatches(listId, { enabled: anyMatched });

  if (isPending) return <EditorSkeleton />;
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
        title="We couldn't load this list"
        message={describeError(error)}
        onRetry={() => void refetch()}
        retrying={isRefetching}
      />
    );
  }

  const onItemError = (failure: unknown) => toast.error(describeError(failure));
  const progress = list.item_count === 0 ? 0 : (list.completed_count / list.item_count) * 100;

  const resultFor = (itemId: string) =>
    matches.data?.results.find((result) => result.item_id === itemId);

  function findProducts() {
    matchList.mutate(undefined, {
      onSuccess: (data) => {
        const found = data.results.filter((r) => r.status !== "unmatched").length;
        toast.success(`Found products for ${found} of ${data.results.length} items`);
      },
      onError: onItemError,
    });
  }

  async function handleDeleteList() {
    try {
      await deleteList.mutateAsync(listId);
      toast.success(`“${list!.name}” deleted`);
      router.replace("/lists");
    } catch (failure) {
      onItemError(failure);
    }
  }

  return (
    <div className="space-y-6">
      <Link
        href="/lists"
        className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <ArrowLeft className="size-4" aria-hidden /> My lists
      </Link>

      <header className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-2">
          <h1 className="text-3xl font-semibold break-words">{list.name}</h1>
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <Badge variant={list.budget ? "secondary" : "outline"} className="gap-1">
              <Wallet aria-hidden />
              {list.budget ? `Budget ${formatMoney(list.budget, list.currency)}` : "No budget"}
            </Badge>
            <span>
              {list.completed_count} of {list.item_count} purchased
            </span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            onClick={findProducts}
            disabled={list.items.length === 0 || matchList.isPending}
          >
            {matchList.isPending ? (
              <Spinner data-icon="inline-start" />
            ) : (
              <PackageSearch data-icon="inline-start" aria-hidden />
            )}
            {anyMatched ? "Refresh matches" : "Find products"}
          </Button>
          <Button asChild variant="secondary">
            <Link href={`/lists/${listId}/compare`}>
              <Scale data-icon="inline-start" aria-hidden /> Compare prices
            </Link>
          </Button>
          <Button asChild>
            <Link href={`/lists/${listId}/scan`}>
              <ScanText data-icon="inline-start" aria-hidden /> Scan a list
            </Link>
          </Button>
          <PasteTextDialog listId={listId} />
          <Button variant="outline" onClick={() => setEditingList(true)}>
            <Pencil data-icon="inline-start" aria-hidden /> Edit
          </Button>
          <Button
            variant="ghost"
            onClick={() => setConfirmingDelete(true)}
            className="text-muted-foreground hover:text-destructive"
          >
            <Trash2 data-icon="inline-start" aria-hidden /> Delete
          </Button>
        </div>
      </header>

      {list.item_count > 0 ? (
        <Progress
          value={progress}
          aria-label={`${list.completed_count} of ${list.item_count} items purchased`}
        />
      ) : null}

      <AddItemForm listId={listId} />

      {list.items.length === 0 ? (
        <EmptyState
          icon={ListPlus}
          title="This list is empty"
          description="Add items one at a time above, or paste a whole list and review it before saving."
        />
      ) : (
        <ul
          aria-label={`Items in ${list.name}`}
          className="divide-y rounded-xl border bg-card shadow-xs"
        >
          {list.items.map((item, index) => (
            <ItemRow
              key={item.id}
              item={item}
              isFirst={index === 0}
              isLast={index === list.items.length - 1}
              onToggle={(is_completed) =>
                updateItem.mutate(
                  { itemId: item.id, body: { is_completed } },
                  { onError: onItemError },
                )
              }
              onMove={(position) =>
                updateItem.mutate({ itemId: item.id, body: { position } }, { onError: onItemError })
              }
              onDelete={() =>
                deleteItem.mutate(item.id, {
                  onSuccess: () => toast.success(`Removed ${item.name}`),
                  onError: onItemError,
                })
              }
              onEdited={() => {
                // One prefix invalidation refreshes this list and the list summaries.
                void queryClient.invalidateQueries({ queryKey: queryKeys.lists });
              }}
            >
              <ItemMatchSummary listId={listId} item={item} result={resultFor(item.id)} />
            </ItemRow>
          ))}
        </ul>
      )}

      <ListFormDialog
        list={list}
        open={editingList}
        onOpenChange={setEditingList}
        onSubmit={(values) => updateList.mutateAsync(values)}
      />
      <ConfirmDeleteDialog
        open={confirmingDelete}
        onOpenChange={setConfirmingDelete}
        title={`Delete “${list.name}”?`}
        description={`This permanently deletes the list and its ${list.item_count} item${list.item_count === 1 ? "" : "s"}.`}
        confirmLabel="Delete list"
        onConfirm={() => void handleDeleteList()}
      />
    </div>
  );
}
