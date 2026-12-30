import { COLOR_ORDER, type Listing, type Wine, type WineColor } from "../api/types";
import { he } from "../i18n/he";
import { countryGroups } from "./menuOrder";

export type ListedWine = Wine & { listing: Listing };

/** Every word of the query must appear somewhere in the wine's details. */
export function matchesWine(w: Wine, query: string): boolean {
  const hay = [w.producer, w.name, w.region, w.country, w.grapes, w.vintage?.toString()]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return query
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .every((t) => hay.includes(t));
}

export function wineLabel(w: Wine): string {
  return [w.producer, w.name, w.vintage].filter(Boolean).join(" ");
}

/** Wines on the menu, by color and then in menu order. */
export function onMenu(wines: Wine[]): ListedWine[] {
  return wines
    .filter((w): w is ListedWine => w.listing?.is_active ?? false)
    .sort(
      (a, b) =>
        COLOR_ORDER.indexOf(a.color) - COLOR_ORDER.indexOf(b.color) ||
        a.listing.display_order - b.listing.display_order,
    );
}

export function menuSections(wines: Wine[]): string[] {
  return [...new Set(onMenu(wines).map((w) => w.listing.section))];
}

/** The menu section already used for this color, so new wines join the existing one. */
export function defaultSection(wines: Wine[], color: WineColor): string {
  return onMenu(wines).find((w) => w.color === color)?.listing.section ?? he.colors[color];
}

export interface ColorGroup {
  color: WineColor;
  countries: { country: string | null; wines: Wine[] }[];
}

/** "שינו, עמק הלואר" is in the Loire: the last part is the wider region. */
const widerRegion = (w: Wine) => w.region?.split(",").at(-1)?.trim() || null;

/** Wines of one region next to each other; regions in order of appearance, unknown last. */
function byRegion(wines: Wine[]): Wine[] {
  const regions = [...new Set(wines.map(widerRegion))].filter((r) => r !== null);
  return [...regions, null].flatMap((r) => wines.filter((w) => widerRegion(w) === r));
}

/**
 * By color, then country, then region. Countries and regions keep the order of the list, which
 * is the menu order. Wines without a country come last.
 */
export function colorGroups(wines: Wine[]): ColorGroup[] {
  return COLOR_ORDER.map((color) => {
    const groups = countryGroups(wines.filter((w) => w.color === color));
    return {
      color,
      countries: [
        ...groups.filter((g) => g.country !== null),
        ...groups.filter((g) => g.country === null),
      ].map((g) => ({ ...g, wines: byRegion(g.wines) })),
    };
  }).filter((g) => g.countries.length > 0);
}
