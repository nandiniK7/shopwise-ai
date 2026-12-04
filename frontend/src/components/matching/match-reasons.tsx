import { Check, Minus, X } from "lucide-react";

import type { ProductMatch } from "@/lib/api/types";

const SIGNAL_LABELS: Record<string, string> = {
  name_similarity: "Name",
  brand: "Brand",
  quantity: "Pack size",
  category: "Category",
  unit_dimension: "Unit",
};
const ORDER = ["name_similarity", "brand", "quantity", "category", "unit_dimension"];

interface Signal {
  score?: number;
  weight?: number;
  result?: string;
  explanation?: string;
}

function Mark({ signal }: { signal: Signal }) {
  const good = signal.result === "compatible" || (signal.score ?? 0) >= 0.9;
  const bad =
    signal.result === "incompatible" || (signal.score !== undefined && signal.score < 0.5);
  if (good) return <Check className="size-3.5 text-primary" aria-label="meets" />;
  if (bad) return <X className="size-3.5 text-destructive" aria-label="does not meet" />;
  return <Minus className="size-3.5 text-muted-foreground" aria-label="partly meets" />;
}

/** "Why this match": every signal the rules-v1 matcher used, in plain words. */
export function MatchReasons({ match }: { match: ProductMatch }) {
  const signals = (match.reasons.signals ?? {}) as Record<string, Signal>;
  const keys = ORDER.filter((key) => key in signals);
  return (
    <details className="group text-sm">
      <summary className="cursor-pointer rounded text-xs font-medium text-primary outline-none select-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50">
        Why this match?
      </summary>
      <ul className="mt-2 space-y-1.5" aria-label={`Match signals for ${match.product.name}`}>
        {keys.map((key) => {
          const signal = signals[key]!;
          return (
            <li key={key} className="flex items-start gap-2">
              <span className="mt-0.5">
                <Mark signal={signal} />
              </span>
              <span className="w-20 shrink-0 text-xs font-medium text-muted-foreground">
                {SIGNAL_LABELS[key] ?? key}
              </span>
              <span className="text-xs">
                {signal.explanation}
                {signal.weight !== undefined && signal.score !== undefined ? (
                  <span className="text-muted-foreground">
                    {" "}
                    (score {signal.score.toFixed(2)}, weight {signal.weight.toFixed(2)})
                  </span>
                ) : null}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="mt-2 text-xs text-muted-foreground">
        Matcher {String(match.reasons.algorithm_version ?? match.algorithm_version)} · overall score{" "}
        {match.score}
      </p>
    </details>
  );
}
