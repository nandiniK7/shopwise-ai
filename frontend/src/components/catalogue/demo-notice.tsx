import { FlaskConical } from "lucide-react";

import { cn } from "@/lib/utils";

/** Page-level disclaimer wherever catalogue prices are listed. */
export function DemoNotice({ className }: { className?: string }) {
  return (
    <p
      className={cn(
        "flex items-start gap-2 rounded-lg border border-highlight/40 bg-highlight/10 px-3 py-2 text-sm text-highlight-foreground",
        className,
      )}
    >
      <FlaskConical className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>
        Demo catalogue: the shops are fictional and every price is illustrative. ShopWise is not
        connected to any real store.
      </span>
    </p>
  );
}
