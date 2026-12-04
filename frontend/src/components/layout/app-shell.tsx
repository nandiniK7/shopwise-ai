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
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/lists", label: "My lists", icon: ListChecks },
  { href: "/scans", label: "My scans", icon: ScanText },
  { href: "/products", label: "Products", icon: PackageSearch },
] as const;

function NavLinks({ pathname }: { pathname: string | null }) {
  return (
    <>
      {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
        const active = pathname !== null && (pathname === href || pathname.startsWith(`${href}/`));
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "inline-flex h-9 items-center gap-2 rounded-lg px-2.5 text-sm font-medium transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50 sm:px-3",
              active
                ? "bg-accent text-accent-foreground"
                : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            <Icon className="size-4" aria-hidden />
            {/* sr-only on phones keeps the accessible name; display:none would remove it */}
            <span className="sr-only sm:not-sr-only">{label}</span>
          </Link>
        );
      })}
    </>
  );
}

function ActiveNavLinks() {
  return <NavLinks pathname={usePathname()} />;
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
      <header className="sticky top-0 z-40 border-b bg-background/80 backdrop-blur-md supports-[backdrop-filter]:bg-background/65">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center gap-3 px-4 sm:gap-6 sm:px-6 lg:px-8">
          <Logo href="/dashboard" />
          <nav aria-label="Main" className="flex items-center gap-1">
            {/* On dynamic routes (/lists/[id]) the pathname is request-time data
                (Cache Components): the fallback shows the same links unhighlighted. */}
            <Suspense fallback={<NavLinks pathname={null} />}>
              <ActiveNavLinks />
            </Suspense>
          </nav>
          <div className="ml-auto">{user ? <UserMenu user={user} /> : null}</div>
        </div>
      </header>
      <main
        id="main"
        className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6 sm:py-10 lg:px-8"
      >
        {children}
      </main>
      <footer className="border-t">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-1 px-4 py-6 text-xs text-muted-foreground sm:flex-row sm:justify-between sm:px-6 lg:px-8">
          <p>ShopWise AI · groceries, food and household essentials</p>
          <p>Prices shown in the MVP are demo data, never live store prices.</p>
        </div>
      </footer>
    </div>
  );
}
