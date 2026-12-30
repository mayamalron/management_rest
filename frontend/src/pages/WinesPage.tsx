import { useMemo, useState } from "react";
import { Link } from "react-router";
import { useCanEdit, useWines } from "../api/hooks";
import { COLOR_ORDER, type Wine } from "../api/types";
import { WineName } from "../components/WineName";
import { he } from "../i18n/he";
import { formatILS } from "../lib/format";
import { matchesWine } from "../lib/wines";

/** The restaurant's wines grouped by color. Editors open a wine by tapping it. */
export function WinesPage() {
  const { data, isPending, isError, refetch } = useWines();
  const [query, setQuery] = useState("");
  const canEdit = useCanEdit();

  const groups = useMemo(() => {
    const filtered = (data ?? []).filter((w) => matchesWine(w, query));
    return COLOR_ORDER.map((color) => ({
      color,
      wines: filtered.filter((w) => w.color === color),
    })).filter((g) => g.wines.length > 0);
  }, [data, query]);

  const total = groups.reduce((n, g) => n + g.wines.length, 0);

  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-4 flex items-center justify-between gap-4">
        <div className="flex items-baseline gap-3">
          <h1 className="text-2xl font-bold text-brand-900">{he.wines.title}</h1>
          {data && <span className="text-sm text-stone-500">{he.wines.count(total)}</span>}
        </div>
        {canEdit && (
          <Link
            to="/wines/new"
            className="rounded-lg bg-brand-800 px-4 py-2.5 text-sm font-medium text-white hover:bg-brand-700"
          >
            {he.wines.add}
          </Link>
        )}
      </div>

      <input
        type="search"
        placeholder={he.wines.search}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="mb-6 w-full rounded-xl border border-stone-300 bg-white px-4 py-3 text-base outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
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
              className="mb-2 border-b border-brand-200 pb-1 text-lg font-bold text-brand-800"
            >
              {he.colors[g.color]}
            </h2>
            <ul className="divide-y divide-stone-200">
              {g.wines.map((w) => (
                <WineRow key={w.id} wine={w} canEdit={canEdit} />
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}

function WineRow({ wine: w, canEdit }: { wine: Wine; canEdit: boolean }) {
  const listing = w.listing?.is_active ? w.listing : null;
  const soldOut = listing?.sold_out ?? false;
  const layout = `flex items-start justify-between gap-4 py-3 ${soldOut ? "opacity-55" : ""}`;
  const content = (
    <>
      <div className="min-w-0">
        <div className="font-medium">
          <WineName wine={w} />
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
          <span className="text-stone-500">{he.wines.notOnMenu}</span>
        )}
      </div>
    </>
  );
  return (
    <li>
      {canEdit ? (
        <Link to={`/wines/${w.id}`} className={`${layout} -mx-2 rounded-lg px-2 hover:bg-stone-100`}>
          {content}
        </Link>
      ) : (
        <div className={layout}>{content}</div>
      )}
    </li>
  );
}
