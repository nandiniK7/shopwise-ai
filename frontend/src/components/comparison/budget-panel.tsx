"use client";

import { AlertTriangle, CircleCheck, Wallet } from "lucide-react";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { DemoDataBadge } from "@/components/catalogue/demo-data-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { useSetBudget } from "@/hooks/use-comparison";
import { describeError } from "@/lib/api/errors";
import type { Budget } from "@/lib/api/types";
import { formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

import { BUDGET_STATUS, MISSING_REASONS } from "./labels";

const DECIMAL = /^\d{1,10}(\.\d{1,2})?$/;

const STATUS_STYLE: Record<Budget["status"], string> = {
  no_budget: "",
  within_budget: "bg-primary/10 text-primary",
  near_budget: "bg-highlight/20 text-highlight-foreground",
  over_budget: "bg-destructive/10 text-destructive",
  incomplete: "bg-muted text-muted-foreground",
};

/** Budget state of the current plan, with an inline form to set or change it. */
export function BudgetPanel({ listId, budget }: { listId: string; budget: Budget }) {
  const setBudget = useSetBudget(listId);
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(budget.budget ?? "");
  const [error, setError] = useState<string | null>(null);
  const currency = budget.currency;
  const total = formatMoney(budget.estimated_total, currency);
  const percent = budget.utilization_percent === null ? null : Number(budget.utilization_percent);

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const amount = value.trim();
    if (!DECIMAL.test(amount)) {
      setError("Enter an amount in rupees, e.g. 2500 or 2500.50.");
      return;
    }
    setError(null);
    setBudget.mutate(amount, {
      onSuccess: (saved) => {
        setEditing(false);
        // The server's decimal string: no float conversion of money in the browser.
        toast.success(`Budget set to ${formatMoney(saved.budget ?? amount, currency)}`);
      },
      onError: (failure) => setError(describeError(failure)),
    });
  }

  function remove() {
    setBudget.mutate(null, {
      onSuccess: () => {
        setValue("");
        setEditing(false);
      },
      onError: (failure) => toast.error(describeError(failure)),
    });
  }

  const form = (
    <form onSubmit={save} className="flex flex-wrap items-start gap-2" noValidate>
      <div className="space-y-1">
        <label htmlFor="budget-amount" className="text-sm font-medium">
          Budget (₹)
        </label>
        <Input
          id="budget-amount"
          inputMode="decimal"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? "budget-error" : undefined}
          className="w-40"
        />
        {error ? (
          <p id="budget-error" role="alert" className="text-xs text-destructive">
            {error}
          </p>
        ) : null}
      </div>
      <div className="flex gap-2 pt-6">
        <Button type="submit" size="sm" disabled={setBudget.isPending}>
          Save budget
        </Button>
        {budget.budget !== null ? (
          <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
            Cancel
          </Button>
        ) : null}
      </div>
    </form>
  );

  return (
    <section
      aria-labelledby="budget-heading"
      className="space-y-4 rounded-xl border bg-card p-4 shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="budget-heading" className="flex items-center gap-2 text-lg font-semibold">
          <Wallet className="size-5" aria-hidden /> Budget
        </h2>
        <Badge className={cn("font-medium", STATUS_STYLE[budget.status])} variant="outline">
          {BUDGET_STATUS[budget.status]}
        </Badge>
      </div>

      {budget.budget === null ? (
        <>
          <p className="text-sm text-muted-foreground">
            Your plan is estimated at <span className="font-medium text-foreground">{total}</span>.
            Set a budget to track it.
          </p>
          {form}
        </>
      ) : (
        <>
          <div className="space-y-2">
            <p className="flex flex-wrap items-baseline gap-x-2 text-sm">
              <span className="text-2xl font-semibold tabular-nums">
                {budget.is_complete ? "" : "at least "}
                {total}
              </span>
              <span className="text-muted-foreground">
                of {formatMoney(budget.budget, currency)}
              </span>
              {budget.contains_demo_prices ? <DemoDataBadge /> : null}
            </p>
            <Progress
              value={Math.min(100, percent ?? 100)}
              aria-label={
                budget.is_complete
                  ? `${budget.utilization_percent ?? "—"}% of budget used`
                  : `At least ${budget.utilization_percent ?? "—"}% of budget used (estimate incomplete)`
              }
              className="h-2"
              indicatorClassName={cn(
                budget.status === "over_budget" && "bg-destructive",
                budget.status === "near_budget" && "bg-highlight",
                budget.status === "incomplete" && "bg-muted-foreground/50",
              )}
            />
            <p className="text-sm" aria-live="polite">
              {budget.status === "over_budget" ? (
                <span className="inline-flex items-center gap-1.5 font-medium text-destructive">
                  <AlertTriangle className="size-4" aria-hidden />
                  {budget.is_complete ? "" : "At least "}
                  {formatMoney(budget.over_budget_amount ?? "0.00", currency)} over budget
                </span>
              ) : budget.is_complete ? (
                <span className="inline-flex items-center gap-1.5">
                  <CircleCheck className="size-4 text-primary" aria-hidden />
                  {formatMoney(budget.remaining ?? "0.00", currency)} remaining ·{" "}
                  {budget.utilization_percent ?? "—"}% used
                </span>
              ) : (
                <span className="text-muted-foreground">
                  Not every item has a price yet, so this is a lower bound — it can only go up.
                </span>
              )}
            </p>
          </div>
          {editing ? (
            form
          ) : (
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setValue(budget.budget ?? "");
                  setEditing(true);
                }}
              >
                Change budget
              </Button>
              <Button size="sm" variant="ghost" onClick={remove} disabled={setBudget.isPending}>
                Remove budget
              </Button>
            </div>
          )}
        </>
      )}

      {budget.unresolved.length > 0 ? (
        <div role="note" className="rounded-lg bg-muted/60 px-3 py-2 text-sm">
          <p className="font-medium">Not included in the estimate:</p>
          <ul className="mt-1 list-disc pl-5 text-muted-foreground">
            {budget.unresolved.map((item) => (
              <li key={item.item_id}>
                <span className="first-letter:uppercase">{item.item_name}</span> —{" "}
                {MISSING_REASONS[item.reason]}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
