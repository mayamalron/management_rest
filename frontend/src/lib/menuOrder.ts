import type { MenuSection, MenuWine } from "../api/types";

export interface CountryGroup<W = MenuWine> {
  country: string | null;
  wines: W[];
}

/** Same rule as the printed menu: countries by first appearance, no country first. */
export function countryGroups<W extends { country: string | null }>(wines: W[]): CountryGroup<W>[] {
  const groups = new Map<string | null, W[]>([[null, []]]);
  for (const w of wines) groups.set(w.country, [...(groups.get(w.country) ?? []), w]);
  return [...groups].map(([country, ws]) => ({ country, wines: ws })).filter((g) => g.wines.length);
}

/** A copy with the item moved one place, or the same order at the ends. */
export function moved<T>(items: readonly T[], from: number, by: -1 | 1): T[] {
  const copy = [...items];
  const to = from + by;
  if (to < 0 || to >= copy.length) return copy;
  [copy[from], copy[to]] = [copy[to]!, copy[from]!];
  return copy;
}

export function groupsOf(section: MenuSection): CountryGroup[] {
  return section.by_country
    ? countryGroups(section.wines)
    : [{ country: null, wines: section.wines }];
}

export function withGroups(section: MenuSection, groups: CountryGroup[]): MenuSection {
  return { ...section, wines: groups.flatMap((g) => g.wines) };
}
