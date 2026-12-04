"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Plus } from "lucide-react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { useAddItem } from "@/hooks/use-lists";
import { describeError } from "@/lib/api/errors";
import { applyApiFieldErrors } from "@/lib/forms";
import { itemFormSchema, itemForApi, type ItemFormValues } from "@/lib/validation/lists";

import { UnitSelect } from "./unit-select";

const EMPTY: ItemFormValues = { name: "", brand: "", quantity: "", unit: "" };

/** Quick "add one item" row at the top of the list editor. */
export function AddItemForm({ listId }: { listId: string }) {
  const addItem = useAddItem(listId);
  const {
    register,
    handleSubmit,
    reset,
    setError,
    setFocus,
    formState: { errors, isSubmitting },
  } = useForm<ItemFormValues>({ resolver: zodResolver(itemFormSchema), defaultValues: EMPTY });

  const submit = handleSubmit(async (values) => {
    try {
      await addItem.mutateAsync(itemForApi(values));
      reset(EMPTY);
      setFocus("name"); // ready for the next item
    } catch (error) {
      const mapped = applyApiFieldErrors(error, setError, {
        name: "name",
        brand: "brand",
        quantity: "quantity",
        unit: "unit",
      });
      if (!mapped) toast.error(describeError(error));
    }
  });

  const firstError =
    errors.name?.message ??
    errors.quantity?.message ??
    errors.unit?.message ??
    errors.brand?.message;

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label="Add an item"
      className="rounded-xl border bg-card p-3 shadow-xs"
    >
      <div className="grid grid-cols-6 gap-2 sm:grid-cols-12">
        <label htmlFor="new-item-name" className="sr-only">
          Item
        </label>
        <Input
          id="new-item-name"
          {...register("name")}
          aria-invalid={Boolean(errors.name)}
          aria-describedby={firstError ? "new-item-error" : undefined}
          placeholder="Add an item, e.g. basmati rice"
          autoComplete="off"
          className="col-span-6 h-9 sm:col-span-5"
        />
        <label htmlFor="new-item-quantity" className="sr-only">
          Quantity
        </label>
        <Input
          id="new-item-quantity"
          {...register("quantity")}
          aria-invalid={Boolean(errors.quantity)}
          inputMode="decimal"
          placeholder="Qty"
          autoComplete="off"
          className="col-span-2 h-9 sm:col-span-2"
        />
        <label htmlFor="new-item-unit" className="sr-only">
          Unit
        </label>
        <UnitSelect
          id="new-item-unit"
          {...register("unit")}
          aria-invalid={Boolean(errors.unit)}
          className="col-span-2 sm:col-span-2"
        />
        <label htmlFor="new-item-brand" className="sr-only">
          Brand (optional)
        </label>
        <Input
          id="new-item-brand"
          {...register("brand")}
          aria-invalid={Boolean(errors.brand)}
          placeholder="Brand"
          autoComplete="off"
          className="col-span-2 h-9 sm:col-span-2"
        />
        <Button
          type="submit"
          disabled={isSubmitting}
          className="col-span-6 h-9 sm:col-span-1"
          aria-label="Add item"
        >
          {isSubmitting ? <Spinner /> : <Plus aria-hidden />}
          <span className="sm:sr-only">Add item</span>
        </Button>
      </div>
      {firstError ? (
        <p id="new-item-error" role="alert" className="mt-2 px-1 text-sm text-destructive">
          {firstError}
        </p>
      ) : null}
    </form>
  );
}
