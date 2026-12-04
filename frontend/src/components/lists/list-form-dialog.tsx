"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState, type ReactNode } from "react";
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
  DialogTrigger,
} from "@/components/ui/dialog";
import { FieldGroup } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { describeError } from "@/lib/api/errors";
import type { ShoppingList } from "@/lib/api/types";
import { applyApiFieldErrors } from "@/lib/forms";
import { budgetForApi, listFormSchema, type ListFormValues } from "@/lib/validation/lists";

interface ListFormDialogProps {
  /** Present when editing an existing list. */
  list?: Pick<ShoppingList, "name" | "budget">;
  /** Omit when the dialog is opened from elsewhere (controlled via open/onOpenChange). */
  trigger?: ReactNode;
  onSubmit: (values: { name: string; budget: string | null }) => Promise<unknown>;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
}

export function ListFormDialog({ list, trigger, onSubmit, ...state }: ListFormDialogProps) {
  const [internalOpen, setInternalOpen] = useState(false);
  const open = state.open ?? internalOpen;
  const setOpen = state.onOpenChange ?? setInternalOpen;
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      {trigger ? <DialogTrigger asChild>{trigger}</DialogTrigger> : null}
      <DialogContent className="sm:max-w-md">
        {/* Mounted only while open, so every opening starts from fresh values. */}
        <ListForm list={list} onSubmit={onSubmit} onDone={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  );
}

function ListForm({
  list,
  onSubmit,
  onDone,
}: Pick<ListFormDialogProps, "list" | "onSubmit"> & { onDone: () => void }) {
  const [formError, setFormError] = useState<string | null>(null);
  const editing = list !== undefined;

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<ListFormValues>({
    resolver: zodResolver(listFormSchema),
    defaultValues: { name: list?.name ?? "", budget: list?.budget ?? "" },
  });

  const submit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      await onSubmit({ name: values.name, budget: budgetForApi(values.budget) });
      toast.success(editing ? "List updated" : `“${values.name}” created`);
      onDone();
    } catch (error) {
      if (!applyApiFieldErrors(error, setError, { name: "name", budget: "budget" })) {
        setFormError(describeError(error));
      }
    }
  });

  return (
    <form onSubmit={submit} noValidate>
      <DialogHeader>
        <DialogTitle>{editing ? "Edit list" : "New shopping list"}</DialogTitle>
        <DialogDescription>
          {editing
            ? "Rename the list or change its budget."
            : "Name your list. A budget is optional; you can add it later."}
        </DialogDescription>
      </DialogHeader>
      <FieldGroup className="my-5 gap-4">
        {formError ? (
          <Alert variant="destructive" role="alert">
            <AlertDescription>{formError}</AlertDescription>
          </Alert>
        ) : null}
        <FormField id="list-name" label="Name" error={errors.name?.message}>
          {(control) => (
            <Input
              {...control}
              {...register("name")}
              placeholder="Weekly groceries"
              autoComplete="off"
            />
          )}
        </FormField>
        <FormField
          id="list-budget"
          label="Budget (₹, optional)"
          error={errors.budget?.message}
          description={editing ? "Leave empty to remove the budget." : undefined}
        >
          {(control) => (
            <Input
              {...control}
              {...register("budget")}
              inputMode="decimal"
              placeholder="2500"
              autoComplete="off"
            />
          )}
        </FormField>
      </FieldGroup>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? <Spinner /> : null}
          {editing ? "Save changes" : "Create list"}
        </Button>
      </DialogFooter>
    </form>
  );
}
