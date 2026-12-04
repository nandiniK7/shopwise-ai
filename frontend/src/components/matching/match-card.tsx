import Link from "next/link";

import { OffersTable } from "@/components/catalogue/offers-table";
import { Badge } from "@/components/ui/badge";
import type { Offer, ProductMatch } from "@/lib/api/types";

import { MatchReasons } from "./match-reasons";

const TYPE_LABELS: Record<ProductMatch["match_type"], string> = {
  exact: "Exact match",
  alternative: "Alternative",
  manual: "Your pick",
};

interface MatchCardProps {
  match: ProductMatch;
  selectedOfferId: string | null;
  onSelect: (offer: Offer) => void;
  selecting: boolean;
}

export function MatchCard({ match, selectedOfferId, onSelect, selecting }: MatchCardProps) {
  const { product } = match;
  const summary = typeof match.reasons.summary === "string" ? match.reasons.summary : null;
  return (
    <article
      aria-label={`${product.name} ${product.package.label}`}
      className="space-y-3 rounded-xl border bg-card p-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <Link
            href={`/products/${product.id}`}
            className="font-medium break-words hover:underline"
            target="_blank"
            rel="noopener"
          >
            {product.name}
          </Link>
          <p className="text-xs text-muted-foreground">
            {product.package.label} · {product.category.name}
          </p>
        </div>
        <Badge variant={match.match_type === "alternative" ? "outline" : "secondary"}>
          {TYPE_LABELS[match.match_type]}
        </Badge>
      </div>
      {summary ? <p className="text-sm text-muted-foreground">{summary}</p> : null}
      <MatchReasons match={match} />
      <OffersTable
        offers={match.offers}
        caption={`Offers for ${product.name} ${product.package.label}`}
        selectedOfferId={selectedOfferId}
        onSelect={onSelect}
        selecting={selecting}
      />
    </article>
  );
}
