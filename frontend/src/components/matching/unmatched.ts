import type { ItemMatches } from "@/lib/api/types";

type Reason = NonNullable<ItemMatches["unmatched_reason"]>;

/** Plain-language versions of the API's unmatched_reason codes. */
export const UNMATCHED_MESSAGES: Record<Reason, string> = {
  no_candidates: "Nothing in the catalogue resembles this item. Try searching for it yourself.",
  all_incompatible_dimension:
    "Similar products exist, but they are sold in a different unit (for example litres instead of kilograms), so they cannot be compared.",
  below_threshold: "Some products were similar, but none closely enough to suggest.",
};
