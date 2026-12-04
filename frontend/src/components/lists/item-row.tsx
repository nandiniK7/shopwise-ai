"use client";

import { ArrowDown, ArrowUp, Pencil, Trash2 } from "lucide-react";
import { useState, type ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import type { ShoppingListItem } from "@/lib/api/types";
import { formatQuantity } from "@/lib/format";
import { cn } from "@/lib/utils";

import { EditItemDialog } from "./edit-item-dialog";

interface ItemRowProps {
  item: ShoppingListItem;
  isFirst: boolean;
  isLast: boolean;
  onToggle: (completed: boolean) => void;
  onMove: (position: number) => void;
  onDelete: () => void;
  onEdited: () => void;
  /** Rendered under the row (e.g. the matched product). */
  children?: ReactNode;
}

export function ItemRow({
  item,
  isFirst,
  isLast,
  onToggle,
  onMove,
  onDelete,
  onEdited,
  children,
}: ItemRowProps) {
  const [editing, setEditing] = useState(false);
  const quantity = formatQuantity(item.quantity, item.unit);
  const checkboxId = `item-${item.id}-done`;
  // Show the original line only when it says something the fields don't.
  const showRaw = item.raw_text.trim().toLowerCase() !== item.name;

  return (
    <li className="px-4 py-3">
      <div className="flex items-center gap-3">
        <Checkbox
          id={checkboxId}
          checked={item.is_completed}
          onCheckedChange={(checked) => onToggle(checked === true)}
          className="size-5"
        />
        <div className="min-w-0 flex-1">
          <label
            htmlFor={checkboxId}
            className={cn(
              "flex flex-wrap items-baseline gap-x-2 gap-y-1 font-medium",
              item.is_completed &&
                "text-muted-foreground line-through decoration-muted-foreground/60",
            )}
          >
            <span className="first-letter:uppercase">{item.name}</span>
            {quantity ? (
              <span className="text-sm font-normal text-muted-foreground">{quantity}</span>
            ) : null}
            {item.brand ? (
              <Badge variant="secondary" className="font-normal">
                {item.brand}
              </Badge>
            ) : null}
            {item.is_completed ? <span className="sr-only">(purchased)</span> : null}
          </label>
          {showRaw ? (
            <p className="mt-0.5 truncate text-xs text-muted-foreground" title={item.raw_text}>
              “{item.raw_text}”
            </p>
          ) : null}
        </div>
        <div className="flex shrink-0 items-center">
          <Button
            variant="ghost"
            size="icon"
            disabled={isFirst}
            onClick={() => onMove(item.position - 1)}
            aria-label={`Move ${item.name} up`}
          >
            <ArrowUp aria-hidden />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            disabled={isLast}
            onClick={() => onMove(item.position + 1)}
            aria-label={`Move ${item.name} down`}
          >
            <ArrowDown aria-hidden />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            onClick={() => setEditing(true)}
            aria-label={`Edit ${item.name}`}
          >
            <Pencil aria-hidden />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            onClick={onDelete}
            aria-label={`Delete ${item.name}`}
            className="text-muted-foreground hover:text-destructive"
          >
            <Trash2 aria-hidden />
          </Button>
        </div>
      </div>
      {children}
      <EditItemDialog item={item} open={editing} onOpenChange={setEditing} onSaved={onEdited} />
    </li>
  );
}
