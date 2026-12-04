/**
 * Display formatting for money and units. The API sends money as decimal
 * STRINGS (e.g. "1874.00") so no value ever passes through a binary float on
 * its way to the screen: Intl.NumberFormat formats the string exactly. The
 * frontend never does arithmetic on money; all calculations happen server-side.
 */

const moneyFormatters = new Map<string, Intl.NumberFormat>();

function moneyFormatter(currency: string): Intl.NumberFormat {
  let formatter = moneyFormatters.get(currency);
  if (!formatter) {
    formatter = new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
    moneyFormatters.set(currency, formatter);
  }
  return formatter;
}

const DECIMAL = /^-?\d+(\.\d+)?$/;

/** "1874.00" → "₹1,874.00". Throws on anything that is not a plain decimal string. */
export function formatMoney(amount: string, currency = "INR"): string {
  if (!DECIMAL.test(amount)) throw new Error(`Not a decimal amount: ${amount}`);
  // String input keeps every digit exact (Intl.NumberFormat v3, Node 20+ / evergreen browsers).
  return moneyFormatter(currency).format(amount as unknown as number);
}

const UNIT_LABELS: Record<string, string> = {
  per_kg: "kg",
  per_litre: "l",
  per_piece: "pc",
};

/** ("53.00", "per_kg") → "₹53.00 / kg". */
export function formatUnitPrice(amount: string, basis: string, currency = "INR"): string {
  const unit = UNIT_LABELS[basis];
  if (!unit) throw new Error(`Unknown unit-price basis: ${basis}`);
  return `${formatMoney(amount, currency)} / ${unit}`;
}

/** ("5", "kg") → "5 kg"; ("1", "dozen") → "1 dozen". Null when there is no quantity. */
export function formatQuantity(quantity: string | null, unit: string | null): string | null {
  if (quantity === null || unit === null) return null;
  return `${quantity} ${unit}`;
}

const shortDate = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short" });

/** ISO timestamp → "23 Nov". */
export function formatShortDate(iso: string): string {
  return shortDate.format(new Date(iso));
}
