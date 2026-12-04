import { cn } from "cn";
import { Loader2Icon } from "lucide-react";

/**
 * Decorative by default (ShopWise change): every spinner in the app sits next to
 * visible text ("Signing in…") or inside a labelled role="status" region
 * (PageLoader). A spinner that announced itself as well would be read twice.
 */
function Spinner({ className, ...props }: React.ComponentProps<"svg">) {
  return (
    <Loader2Icon
      data-slot="spinner"
      aria-hidden="true"
      className={cn("size-4 animate-spin", className)}
      {...props}
    />
  );
}

export { Spinner };
