import { ShoppingBasket } from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

export function LogoMark({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "grid size-8 place-items-center rounded-lg bg-gradient-to-br from-primary to-[oklch(0.45_0.12_175)] text-primary-foreground shadow-sm ring-1 ring-black/5",
        className,
      )}
    >
      <ShoppingBasket className="size-4.5" strokeWidth={2.25} />
    </span>
  );
}

export function Logo({ href = "/", className }: { href?: string; className?: string }) {
  return (
    <Link
      href={href}
      className={cn(
        "inline-flex items-center gap-2.5 rounded-md font-semibold tracking-tight outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
        className,
      )}
    >
      <LogoMark />
      <span className="text-[15px]">
        ShopWise <span className="text-primary">AI</span>
      </span>
    </Link>
  );
}
