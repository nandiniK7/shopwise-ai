/** Plain-language labels for comparison/budget codes sent by the API. */
import type {
  Basket,
  Budget,
  ComparisonOption,
  ItemComparison,
  MissingItem,
} from "@/lib/api/types";

export const MISSING_REASONS: Record<MissingItem["reason"], string> = {
  not_matched: "no matching product yet",
  not_sold: "not sold here",
  out_of_stock: "out of stock",
  incompatible_unit: "only sold in a different unit",
  no_valid_offers: "no buyable offer",
};

export const BASKET_STATUS: Record<Basket["status"], string> = {
  complete: "Complete basket",
  partial: "Partial basket",
  unavailable: "Unavailable",
};

export const ITEM_STATUS: Record<ItemComparison["status"], string> = {
  priced: "Priced",
  no_valid_offers: "No buyable offer",
  not_matched: "Not matched yet",
  completed: "Purchased",
};

export const OFFER_STATUS: Record<ComparisonOption["status"], string> = {
  valid: "Available",
  out_of_stock: "Out of stock",
  availability_unknown: "Availability unknown",
  incompatible_unit: "Different unit",
  unknown_pack_size: "Pack size unknown",
};

export const BUDGET_STATUS: Record<Budget["status"], string> = {
  no_budget: "No budget set",
  within_budget: "Within budget",
  near_budget: "Near budget",
  over_budget: "Over budget",
  incomplete: "Incomplete estimate",
};
