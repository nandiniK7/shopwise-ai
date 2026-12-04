import type { FieldValues, Path, UseFormSetError } from "react-hook-form";

import { ApiError } from "@/lib/api/errors";

/**
 * Show server-side validation errors next to the matching inputs.
 * `fieldMap` maps API field names (e.g. "display_name") to form field names.
 * Returns true if at least one error was attached to a field.
 */
export function applyApiFieldErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fieldMap: Record<string, Path<T>>,
): boolean {
  if (!(error instanceof ApiError) || error.details.length === 0) return false;
  let applied = false;
  for (const { field, issue } of error.details) {
    const target = fieldMap[field];
    if (!target) continue;
    // Pydantic messages ("String should have at least 10 characters") read fine
    // once capitalised; they never contain the submitted value.
    const message = issue.charAt(0).toUpperCase() + issue.slice(1);
    setError(target, { type: "server", message }, { shouldFocus: !applied });
    applied = true;
  }
  return applied;
}
