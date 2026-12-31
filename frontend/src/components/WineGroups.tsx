import type { ReactNode } from "react";
import type { Wine } from "../api/types";
import { he } from "../i18n/he";
import { colorGroups } from "../lib/wines";

/** Wines under color headings, and under those, country headings. */
export function WineGroups({
  wines,
  children,
}: {
  wines: Wine[];
  children: (wine: Wine) => ReactNode;
}) {
  return (
    <div className="space-y-8">
      {colorGroups(wines).map(({ color, countries }) => (
        <section key={color} aria-label={he.colors[color]}>
          <h2 className="mb-3 border-b border-brand-200 pb-1 text-xl font-bold text-brand-800">
            {he.colors[color]}
          </h2>
          <div className="space-y-5">
            {countries.map(({ country, wines: group }) => (
              <section key={country ?? ""} aria-label={country ?? he.menu.noCountry}>
                <h3 className="text-base font-bold text-stone-600">
                  <bdi>{country ?? he.menu.noCountry}</bdi>
                </h3>
                <ul className="divide-y divide-stone-200">
                  {group.map((w) => (
                    <li key={w.id}>{children(w)}</li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
