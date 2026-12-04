import { Check, Scale, ScanLine, Wallet } from "lucide-react";

import { Logo } from "@/components/brand/logo";

const HIGHLIGHTS = [
  { icon: ScanLine, text: "Type, paste or photograph your grocery list" },
  { icon: Scale, text: "Compare 1 kg vs 2 × 500 g fairly, by unit price" },
  { icon: Wallet, text: "See your total and stay within budget" },
] as const;

export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="grid min-h-full flex-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <aside className="relative hidden overflow-hidden bg-[oklch(0.3_0.06_165)] text-white lg:flex lg:flex-col lg:justify-between lg:p-12">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(60rem_40rem_at_-10%_-10%,oklch(0.55_0.14_158/0.55),transparent),radial-gradient(40rem_30rem_at_110%_110%,oklch(0.75_0.14_80/0.25),transparent)]"
        />
        <Logo className="relative [&_span:last-child_span]:text-[oklch(0.85_0.12_158)]" />
        <div className="relative max-w-md space-y-8">
          <h2 className="text-4xl leading-tight font-semibold">
            Shop smarter for the things you buy every week.
          </h2>
          <ul className="space-y-4">
            {HIGHLIGHTS.map(({ icon: Icon, text }) => (
              <li key={text} className="flex items-center gap-3 text-white/85">
                <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-white/10 ring-1 ring-white/15">
                  <Icon className="size-4.5" aria-hidden />
                </span>
                {text}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative flex items-center gap-2 text-sm text-white/65">
          <Check className="size-4" aria-hidden />
          Honest prices: demo data is always labelled as demo.
        </p>
      </aside>

      <div className="flex flex-col px-4 py-8 sm:px-8">
        <div className="lg:hidden">
          <Logo />
        </div>
        <main className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">
          {children}
        </main>
      </div>
    </div>
  );
}
