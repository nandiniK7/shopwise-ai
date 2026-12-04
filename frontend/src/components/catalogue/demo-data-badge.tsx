import { FlaskConical } from "lucide-react";

import { Badge } from "@/components/ui/badge";

/**
 * Shown next to every seed-data price (data_source = "seed", ADR-012), so demo
 * prices can never be mistaken for live store prices.
 */
export function DemoDataBadge() {
  return (
    <Badge
      variant="outline"
      className="border-highlight/50 bg-highlight/15 text-highlight-foreground"
      title="Demo data: not a live store price"
    >
      <FlaskConical aria-hidden />
      Demo price
    </Badge>
  );
}
