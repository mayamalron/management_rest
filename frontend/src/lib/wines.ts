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

/**
 * By color, then country. Countries keep the order of the list, which is the menu order,
 * so the list reads like the printed menu. Wines without a country come last.
 */
export function colorGroups(wines: Wine[]): ColorGroup[] {
  return COLOR_ORDER.map((color) => {
    const groups = countryGroups(wines.filter((w) => w.color === color));
    return {
      color,
      countries: [
        ...groups.filter((g) => g.country !== null),
        ...groups.filter((g) => g.country === null),
      ],
    };
  }).filter((g) => g.countries.length > 0);
}
