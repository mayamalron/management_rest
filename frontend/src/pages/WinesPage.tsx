import { useMemo, useState } from "react";
import { useWines } from "../api/hooks";
import { COLOR_ORDER, type Wine } from "../api/types";
import { he } from "../i18n/he";
import { formatILS } from "../lib/format";

function matches(w: Wine, q: string): boolean {
  if (!q) return true;
  const hay = [w.producer, w.name, w.region, w.country, w.grapes, w.vintage?.toString()]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return q
    .toLowerCase()
    .split(/\s+/)
    .every((t) => hay.includes(t));
}

/** Phase 1: read-only list of the restaurant's wines, grouped by color. CRUD comes in phase 2. */
export function WinesPage() {
  const { data, isPending, isError, refetch } = useWines();
  const [query, setQuery] = useState("");

  const groups = useMemo(() => {
    const filtered = (data ?? []).filter((w) => matches(w, query.trim()));
    return COLOR_ORDER.map((color) => ({
      color,
      wines: filtered.filter((w) => w.color === color),
    })).filter((g) => g.wines.length > 0);
  }, [data, query]);

  const total = groups.reduce((n, g) => n + g.wines.length, 0);

  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-4 flex items-baseline justify-between gap-4">
        <h1 className="text-2xl font-bold text-wine-900">{he.wines.title}</h1>
        {data && <span className="text-sm text-stone-500">{he.wines.count(total)}</span>}
      </div>

      <input
        type="search"
        placeholder={he.wines.search}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="mb-6 w-full rounded-xl border border-stone-300 bg-white px-4 py-3 text-base outline-none focus:border-wine-600 focus:ring-2 focus:ring-wine-100"
      />

      {isPending && <p className="text-stone-500">{he.common.loading}</p>}
      {isError && (
        <p className="text-red-700">
          {he.common.error}{" "}
          <button type="button" className="underline" onClick={() => refetch()}>
            {he.common.retry}
          </button>
        </p>
      )}
      {data && total === 0 && <p className="text-stone-500">{he.wines.empty}</p>}

      <div className="space-y-8">
        {groups.map((g) => (
          <section key={g.color} aria-labelledby={`sec-${g.color}`}>
            <h2
              id={`sec-${g.color}`}
              className="mb-2 border-b border-wine-200 pb-1 text-lg font-bold text-wine-800"
            >
              {he.colors[g.color]}
            </h2>
            <ul className="divide-y divide-stone-200">
              {g.wines.map((w) => (
                <WineRow key={w.id} wine={w} />
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}

function WineRow({ wine: w }: { wine: Wine }) {
  const listing = w.listings.find((l) => l.is_active);
  const soldOut = listing?.sold_out ?? false;
  return (
    <li className={`flex items-start justify-between gap-4 py-3 ${soldOut ? "opacity-55" : ""}`}>
      <div className="min-w-0">
        {/* Isolate each name (Hebrew or Latin) so mixed directions and punctuation stay put.
            No dir="auto" here: it ignores <bdi> text and would lay Hebrew rows out left-to-right. */}
        <div className="font-medium">
          <bdi>{w.producer}</bdi> · <bdi>{w.name}</bdi>{" "}
          {w.vintage && <span className="num text-stone-500">{w.vintage}</span>}
        </div>
        <div className="text-sm text-stone-500">
          {[w.region, w.country].filter(Boolean).map((part, i) => (
            <span key={i}>
              {i > 0 && ", "}
              <bdi>{part}</bdi>
            </span>
          ))}
          {w.grapes && (
            <>
              {" · "}
              <bdi>{w.grapes}</bdi>
            </>
          )}
        </div>
      </div>
      <div className="shrink-0 text-end text-sm">
        {soldOut && (
          <span className="mb-1 inline-block rounded-full bg-stone-200 px-2 py-0.5 text-xs font-medium text-stone-700">
            {he.wines.soldOut}
          </span>
        )}
        {listing ? (
          <>
            <div>
              <span className="text-stone-500">{he.wines.bottle} </span>
              <span className="num font-medium">{formatILS(listing.bottle_price)}</span>
            </div>
            {listing.glass_price && (
              <div>
                <span className="text-stone-500">{he.wines.glass} </span>
                <span className="num">{formatILS(listing.glass_price)}</span>
              </div>
            )}
          </>
        ) : (
          <span className="text-stone-400">{he.wines.notOnMenu}</span>
        )}
      </div>
    </li>
  );
}
