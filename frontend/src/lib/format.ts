export const TIMEZONE = "Asia/Jerusalem";

const dateParts = new Intl.DateTimeFormat("en-GB", {
  timeZone: TIMEZONE,
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
});

/** DD/MM/YYYY in Israel time. Accepts a Date or an ISO string. */
export function formatDate(value: Date | string): string {
  const d = typeof value === "string" ? new Date(value) : value;
  const p = Object.fromEntries(dateParts.formatToParts(d).map((x) => [x.type, x.value]));
  return `${p.day}/${p.month}/${p.year}`;
}

const timeParts = new Intl.DateTimeFormat("en-GB", {
  timeZone: TIMEZONE,
  hour: "2-digit",
  minute: "2-digit",
});

/** DD/MM/YYYY HH:MM in Israel time. */
export const formatDateTime = (value: string): string =>
  `${formatDate(value)} ${timeParts.format(new Date(value))}`;

/**
 * Format an ILS amount. Money arrives from the API as a decimal string ("250.00");
 * we only format it here and never do arithmetic on it in the browser.
 */
export function formatILS(amount: string | null | undefined): string {
  if (amount == null || amount === "") return "";
  const [intPart = "0", frac = "00"] = amount.split(".");
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const decimals = /^0*$/.test(frac) ? "" : `.${frac.padEnd(2, "0").slice(0, 2)}`;
  return `₪${grouped}${decimals}`;
}

/** YYYY-MM-DD of an instant in Israel, optionally some days earlier. */
export function israelDay(value: Date | string = new Date(), daysAgo = 0): string {
  const [d, m, y] = formatDate(value).split("/").map(Number) as [number, number, number];
  return new Date(Date.UTC(y, m - 1, d - daysAgo)).toISOString().slice(0, 10);
}

/** "5.000" -> "5", "4.500" -> "4.5" */
export function formatQuantity(quantity: string): string {
  return quantity.includes(".") ? quantity.replace(/\.?0+$/, "") : quantity;
}

const PRICE = /^\d{1,7}(\.\d{1,2})?$/;
/** A price as a person types it: above zero, up to two decimals. */
export const isPrice = (v: string) => PRICE.test(v.trim()) && Number(v) > 0;

/** "210.00" -> "210" for editing; the value stays a string throughout. */
export const editablePrice = (price: string | null | undefined) => price?.replace(/\.00$/, "") ?? "";
