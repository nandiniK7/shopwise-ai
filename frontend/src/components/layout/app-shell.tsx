"use client";

import { LayoutDashboard, ListChecks, PackageSearch, ScanText } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, type ReactNode } from "react";

import { Logo } from "@/components/brand/logo";
import { useSession } from "@/hooks/use-session";
import { cn } from "@/lib/utils";

import { UserMenu } from "./user-menu";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", compactLabel: "Home", icon: LayoutDashboard },
  { href: "/lists", label: "My lists", compactLabel: "Lists", icon: ListChecks },
  { href: "/scans", label: "My scans", compactLabel: "Scans", icon: ScanText },
  { href: "/products", label: "Products", compactLabel: "Shop", icon: PackageSearch },
] as const;

function NavLinks({ pathname, mobile = false }: { pathname: string | null; mobile?: boolean }) {
  return (
    <>
      {NAV_ITEMS.map(({ href, label, compactLabel, icon: Icon }) => {
        const active = pathname !== null && (pathname === href || pathname.startsWith(`${href}/`));
        return (
          <Link
            key={href}
            href={href}
            aria-label={mobile ? label : undefined}
            aria-current={active ? "page" : undefined}
            className={cn(
              mobile
                ? "flex min-w-0 flex-1 flex-col items-center gap-1 rounded-lg px-1 py-2 text-[11px] font-medium transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                : "inline-flex h-9 items-center gap-2 rounded-lg px-2.5 text-sm font-medium transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50 sm:px-3",
              active
                ? "bg-accent text-accent-foreground"
                : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            <Icon className={cn(mobile ? "size-5" : "size-4")} aria-hidden />
            {mobile ? <span aria-hidden>{compactLabel}</span> : <span>{label}</span>}
          </Link>
        );
      })}
    </>
  );
}

function ActiveNavLinks({ mobile = false }: { mobile?: boolean }) {
  return <NavLinks pathname={usePathname()} mobile={mobile} />;
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user } = useSession();

  return (
    <div className="flex min-h-full flex-1 flex-col">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:absolute focus:top-3 focus:left-3"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-40 border-b bg-background/90 backdrop-blur-md supports-[backdrop-filter]:bg-background/75">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center gap-3 px-4 sm:gap-6 sm:px-6 lg:px-8">
          <Logo href="/dashboard" />
          <nav aria-label="Main" className="hidden items-center gap-1 sm:flex">
            <Suspense fallback={<NavLinks pathname={null} />}>
              <ActiveNavLinks />
            </Suspense>
          </nav>
          <div className="ml-auto">{user ? <UserMenu user={user} /> : null}</div>
        </div>
      </header>
      <main
        id="main"
        className="mx-auto w-full max-w-6xl flex-1 px-4 pt-8 pb-28 sm:px-6 sm:py-10 lg:px-8"
      >
        {children}
      </main>
      <footer className="border-t">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-1 px-4 py-6 text-xs text-muted-foreground sm:flex-row sm:justify-between sm:px-6 lg:px-8">
          <p>ShopWise AI · groceries, food and household essentials</p>
          <p>Prices shown in the MVP are demo data, never live store prices.</p>
        </div>
      </footer>
      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-40 border-t bg-background/95 px-2 pt-1 pb-[max(env(safe-area-inset-bottom),0.5rem)] shadow-lg backdrop-blur sm:hidden"
      >
        <div className="mx-auto flex max-w-lg items-stretch gap-1">
          <Suspense fallback={<NavLinks pathname={null} mobile />}>
            <ActiveNavLinks mobile />
          </Suspense>
        </div>
      </nav>
    </div>
  );
}
