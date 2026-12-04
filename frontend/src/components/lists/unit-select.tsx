import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";
import { UNITS } from "@/lib/validation/lists";

/**
 * A native <select>: fully keyboard- and screen-reader-accessible, and it opens
 * the platform picker on phones.
 */
export function UnitSelect({ className, ...props }: ComponentProps<"select">) {
  return (
    <select
      className={cn(
        "h-9 w-full min-w-0 rounded-lg border border-input bg-transparent px-2 text-sm transition-colors outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 dark:bg-input/30",
        className,
      )}
      {...props}
    >
      <option value="">Unit</option>
      {UNITS.map((unit) => (
        <option key={unit.value} value={unit.value}>
          {unit.label}
        </option>
      ))}
    </select>
  );
}
