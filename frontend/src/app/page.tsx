import Image from "next/image";
import Link from "next/link";
import { ArrowRight, BadgeCheck, ListChecks, Scale, ScanLine, Wallet } from "lucide-react";

import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";

const FEATURES = [
  {
    icon: ListChecks,
    title: "Start with what you need",
    body: "Type items one by one, paste a sentence, or scan a paper list. Review every suggestion before it is saved.",
  },
  {
    icon: Scale,
    title: "Compare like for like",
    body: "See pack sizes, unit prices, and matching details together. Different measurement types stay separate.",
  },
  {
    icon: Wallet,
    title: "Keep your budget in view",
    body: "Set a budget for each list and review product-level choices, basket totals, and available comparisons.",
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
        <section
          aria-labelledby="hero-heading"
          className="mx-auto grid w-full max-w-6xl items-center gap-10 px-4 pt-10 pb-16 sm:px-6 sm:pt-16 lg:grid-cols-[1fr_0.9fr] lg:gap-16 lg:px-8 lg:pt-20 lg:pb-24"
        >
          <div className="flex flex-col items-start">
            <p className="inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1.5 text-sm font-medium text-muted-foreground">
              <BadgeCheck className="size-4 text-primary" aria-hidden />A calmer way to plan your
              next shop
            </p>
            <h1
              id="hero-heading"
              className="mt-6 max-w-2xl text-4xl leading-tight font-semibold sm:text-5xl lg:text-6xl"
            >
              A better shop starts with a <span className="text-primary">clearer list.</span>
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-pretty text-muted-foreground">
              Organise what you need, compare catalogue options with pack sizes in view, and check
              your basket against a budget before you head out.
            </p>
            <div className="mt-8 flex w-full flex-col gap-3 sm:w-auto sm:flex-row">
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
            <p className="mt-5 max-w-lg text-sm leading-relaxed text-muted-foreground">
              List suggestions use a rule-based parser. Catalogue prices and availability are
              illustrative demo data, not live retailer offers.
            </p>
          </div>
          <figure className="flex flex-col gap-3">
            <div className="relative aspect-[4/3] overflow-hidden rounded-3xl border bg-muted shadow-lg">
              <Image
                src="/images/shopwise-market-still-life.png"
                alt="A paper shopping list beside fresh produce and everyday groceries"
                fill
                priority
                sizes="(max-width: 1024px) 100vw, 44vw"
                className="object-cover"
              />
            </div>
            <figcaption className="flex items-center gap-2 px-1 text-sm text-muted-foreground">
              <ScanLine className="size-4 shrink-0 text-primary" aria-hidden />
              From a note on paper to a list you can review and refine.
            </figcaption>
          </figure>
        </section>

        <section aria-labelledby="features-heading" className="border-y bg-muted/30">
          <div className="mx-auto w-full max-w-6xl px-4 py-14 sm:px-6 sm:py-16 lg:px-8">
            <div className="mb-8 flex flex-col gap-2">
              <p className="text-sm font-semibold text-primary">Made for everyday decisions</p>
              <h2 id="features-heading" className="text-2xl font-semibold sm:text-3xl">
                Less guesswork. More useful context.
              </h2>
            </div>
            <ul className="grid gap-4 md:grid-cols-3">
              {FEATURES.map(({ icon: Icon, title, body }) => (
                <li
                  key={title}
                  className="flex flex-col gap-4 rounded-2xl border bg-card p-5 sm:p-6"
                >
                  <span className="grid size-11 place-items-center rounded-xl bg-accent text-accent-foreground">
                    <Icon className="size-5" aria-hidden />
                  </span>
                  <div className="flex flex-col gap-2">
                    <h3 className="text-lg font-semibold">{title}</h3>
                    <p className="text-sm leading-relaxed text-pretty text-muted-foreground">
                      {body}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section
          aria-labelledby="steps-heading"
          className="mx-auto flex w-full max-w-6xl flex-col gap-8 px-4 py-14 sm:px-6 lg:flex-row lg:items-center lg:justify-between lg:px-8 lg:py-16"
        >
          <div className="max-w-lg">
            <p className="text-sm font-semibold text-primary">A simple flow</p>
            <h2 id="steps-heading" className="mt-2 text-2xl font-semibold sm:text-3xl">
              From your list to a more informed basket.
            </h2>
          </div>
          <ul className="flex flex-col gap-4 text-sm sm:flex-row sm:gap-8">
            <li className="flex items-center gap-3">
              <span className="grid size-9 shrink-0 place-items-center rounded-full bg-accent text-accent-foreground">
                <ListChecks aria-hidden />
              </span>
              <span>Write or scan a list</span>
            </li>
            <li className="flex items-center gap-3">
              <span className="grid size-9 shrink-0 place-items-center rounded-full bg-accent text-accent-foreground">
                <Scale aria-hidden />
              </span>
              <span>Match and compare</span>
            </li>
            <li className="flex items-center gap-3">
              <span className="grid size-9 shrink-0 place-items-center rounded-full bg-accent text-accent-foreground">
                <Wallet aria-hidden />
              </span>
              <span>Check your budget</span>
            </li>
          </ul>
        </section>
      </main>

      <footer className="border-t">
        <p className="mx-auto w-full max-w-6xl px-4 py-6 text-xs leading-relaxed text-muted-foreground sm:px-6 lg:px-8">
          ShopWise AI is a portfolio project. Its catalogue is seeded demo data; there are no live
          store prices, verified offers, or real-time availability.
        </p>
      </footer>
    </div>
  );
}
