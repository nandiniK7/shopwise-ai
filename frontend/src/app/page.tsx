import { ArrowRight, BadgeCheck, Scale, ScanLine, Wallet } from "lucide-react";
import Link from "next/link";

import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";

const FEATURES = [
  {
    icon: ScanLine,
    title: "Lists that write themselves",
    body: "Type or paste a list like “2 kg atta, 1 l milk”, or photograph a handwritten one. You review every item before it's saved.",
  },
  {
    icon: Scale,
    title: "Fair comparisons",
    body: "Pack sizes are normalised to a unit price, so 1 kg and 2 × 500 g are compared like for like. Mass is never compared with volume.",
  },
  {
    icon: Wallet,
    title: "Budget at a glance",
    body: "See what your list costs and how far it is from your budget, with exact money maths and no rounding surprises.",
  },
] as const;

export default function LandingPage() {
  return (
    <div className="flex min-h-full flex-1 flex-col">
      <header className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <Logo />
        <nav aria-label="Account" className="flex items-center gap-2">
          <Button asChild variant="ghost" size="lg">
            <Link href="/login">Log in</Link>
          </Button>
          <Button asChild size="lg">
            <Link href="/register">Get started</Link>
          </Button>
        </nav>
      </header>

      <main className="flex-1">
        <section className="relative overflow-hidden">
          <div
            aria-hidden
            className="pointer-events-none absolute inset-x-0 -top-40 -z-10 h-[36rem] bg-[radial-gradient(50%_50%_at_50%_0%,oklch(0.85_0.09_158/0.45),transparent)] dark:bg-[radial-gradient(50%_50%_at_50%_0%,oklch(0.45_0.1_158/0.35),transparent)]"
          />
          <div className="mx-auto max-w-3xl px-4 pt-16 pb-20 text-center sm:px-6 sm:pt-24">
            <p className="mx-auto mb-6 inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1 text-xs font-medium text-muted-foreground shadow-xs">
              <BadgeCheck className="size-3.5 text-primary" aria-hidden />
              Groceries, food and household essentials
            </p>
            <h1 className="text-4xl leading-[1.05] font-semibold sm:text-6xl">
              Your grocery list, <span className="text-primary">priced smarter</span>.
            </h1>
            <p className="mx-auto mt-6 max-w-xl text-lg text-pretty text-muted-foreground">
              ShopWise turns everyday shopping lists into clear, comparable options, so you know
              what you&apos;ll spend before you shop.
            </p>
            <div className="mt-10 flex flex-col justify-center gap-3 sm:flex-row">
              <Button asChild size="xl">
                <Link href="/register">
                  Create a free account
                  <ArrowRight data-icon="inline-end" aria-hidden />
                </Link>
              </Button>
              <Button asChild size="xl" variant="outline">
                <Link href="/login">I already have an account</Link>
              </Button>
            </div>
          </div>
        </section>

        <section aria-labelledby="features-heading" className="border-t bg-muted/30">
          <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:px-8">
            <h2 id="features-heading" className="sr-only">
              Features
            </h2>
            <ul className="grid gap-6 md:grid-cols-3">
              {FEATURES.map(({ icon: Icon, title, body }) => (
                <li key={title} className="rounded-xl border bg-card p-6 shadow-xs">
                  <span className="mb-4 grid size-10 place-items-center rounded-lg bg-accent text-accent-foreground">
                    <Icon className="size-5" aria-hidden />
                  </span>
                  <h3 className="font-semibold">{title}</h3>
                  <p className="mt-2 text-sm text-pretty text-muted-foreground">{body}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>
      </main>

      <footer className="border-t">
        <p className="mx-auto max-w-6xl px-4 py-6 text-xs text-muted-foreground sm:px-6 lg:px-8">
          ShopWise AI is a portfolio project. Prices in the MVP are demo data and are always
          labelled as such; there are no live store prices or availability.
        </p>
      </footer>
    </div>
  );
}
