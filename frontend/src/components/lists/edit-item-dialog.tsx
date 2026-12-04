"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { FormField } from "@/components/forms/form-field";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FieldGroup } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { describeError } from "@/lib/api/errors";
import { updateItem } from "@/lib/api/lists";
import type { ShoppingListItem } from "@/lib/api/types";
import { applyApiFieldErrors } from "@/lib/forms";
import {
  itemFormSchema,
  itemForApi,
  type ItemFormValues,
  type UnitCode,
} from "@/lib/validation/lists";

import { UnitSelect } from "./unit-select";

function valuesOf(item: ShoppingListItem): ItemFormValues {
  return {
    name: item.name,
    brand: item.brand ?? "",
    quantity: item.quantity ?? "",
    unit: (item.unit ?? "") as UnitCode | "",
  };
}

interface EditItemDialogProps {
  item: ShoppingListItem;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}

export function EditItemDialog({ item, open, onOpenChange, onSaved }: EditItemDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        {/* Mounted only while open: each opening starts from the item's current values. */}
        <EditItemForm item={item} onSaved={onSaved} onDone={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}

function EditItemForm({
  item,
  onSaved,
  onDone,
}: Pick<EditItemDialogProps, "item" | "onSaved"> & { onDone: () => void }) {
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<ItemFormValues>({
    resolver: zodResolver(itemFormSchema),
    defaultValues: valuesOf(item),
  });

  const submit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      // raw_text is never sent: the original line cannot be edited.
      await updateItem(item.id, itemForApi(values));
      toast.success("Item updated");
      onSaved();
      onDone();
    } catch (error) {
      const mapped = applyApiFieldErrors(error, setError, {
        name: "name",
        brand: "brand",
        quantity: "quantity",
        unit: "unit",
      });
      if (!mapped) setFormError(describeError(error));
    }
  });

  return (
    <form onSubmit={submit} noValidate>
      <DialogHeader>
        <DialogTitle>Edit item</DialogTitle>
        <DialogDescription>
          Original text: <q className="font-medium text-foreground">{item.raw_text}</q>
          <span className="block text-xs">The original text is kept as you entered it.</span>
        </DialogDescription>
      </DialogHeader>
      <FieldGroup className="my-5 gap-4">
        {formError ? (
          <Alert variant="destructive" role="alert">
            <AlertDescription>{formError}</AlertDescription>
          </Alert>
        ) : null}
        <FormField id="edit-item-name" label="Item" error={errors.name?.message}>
          {(control) => <Input {...control} {...register("name")} autoComplete="off" />}
        </FormField>
        <div className="grid grid-cols-2 gap-3">
          <FormField id="edit-item-quantity" label="Quantity" error={errors.quantity?.message}>
            {(control) => (
              <Input
                {...control}
                {...register("quantity")}
                inputMode="decimal"
                autoComplete="off"
              />
            )}
          </FormField>
          <FormField id="edit-item-unit" label="Unit" error={errors.unit?.message}>
            {(control) => <UnitSelect {...control} {...register("unit")} />}
          </FormField>
        </div>
        <FormField id="edit-item-brand" label="Brand (optional)" error={errors.brand?.message}>
          {(control) => <Input {...control} {...register("brand")} autoComplete="off" />}
        </FormField>
      </FieldGroup>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? <Spinner /> : null}
          Save item
        </Button>
      </DialogFooter>
    </form>
  );
}
