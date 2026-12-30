import { useMemo, useState } from "react";
import { errorText } from "../api/client";
import { useSetSoldOut, useWines } from "../api/hooks";
import { LoadState } from "../components/form";
import { useToast } from "../components/toastContext";
import { WineName } from "../components/WineName";
import { he } from "../i18n/he";
import { formatDate, israelDay } from "../lib/format";
import { type ListedWine, matchesWine, onMenu, wineLabel } from "../lib/wines";

/**
 * Used on a phone during service: one tap marks a wine sold out, with undo.
 * "Select many" records several at once, by default as sold out yesterday.
 */
export function SoldOutPage() {
  const { data, isError, refetch } = useWines();
  const setSoldOut = useSetSoldOut();
  const toast = useToast();
  const [query, setQuery] = useState("");
  /** Selected listing ids, or null when not selecting. */
  const [selected, setSelected] = useState<ReadonlySet<string> | null>(null);
  const [yesterday, setYesterday] = useState(true);

  const wines = useMemo(() => onMenu(data ?? []), [data]);
  const found = wines.filter((w) => matchesWine(w, query));
  const soldOut = found.filter((w) => w.listing.sold_out);
  const available = found.filter((w) => !w.listing.sold_out);
  const sections = [...new Set(available.map((w) => w.listing.section))];

  const fail = (e: unknown) => toast({ text: errorText(e), error: true });
  // mutateAsync, not mutate callbacks: undo must still work after leaving this page.
  const change = (listingIds: string[], isSoldOut: boolean, on?: string) =>
    setSoldOut.mutateAsync({ listingIds, soldOut: isSoldOut, on });
  const undo = (listingIds: string[], wasSoldOut: boolean, on?: string) => () =>
    void change(listingIds, wasSoldOut, on).catch(fail);

  function markOne(w: ListedWine) {
    change([w.listing.id], true).then(
      (r) =>
        toast({ text: he.soldOut.marked(wineLabel(w)), undo: undo(r.changed_ids, false) }),
      fail,
    );
  }

  function markBack(w: ListedWine) {
    const day = w.listing.sold_out_at ? israelDay(w.listing.sold_out_at) : undefined;
    change([w.listing.id], false).then(
      (r) =>
        toast({ text: he.soldOut.returned(wineLabel(w)), undo: undo(r.changed_ids, true, day) }),
      fail,
    );
  }

  function markSelected() {
    if (!selected?.size) return;
    change([...selected], true, yesterday ? israelDay(new Date(), 1) : undefined).then((r) => {
      setSelected(null);
      const n = r.changed_ids.length;
      toast({ text: he.soldOut.markedMany(n), undo: n ? undo(r.changed_ids, false) : undefined });
    }, fail);
  }

  function toggle(id: string) {
    const next = new Set(selected);
    if (!next.delete(id)) next.add(id);
    setSelected(next);
  }

  return (
    <div className={`mx-auto max-w-2xl ${selected ? "pb-32" : ""}`}>
      <div className="mb-4 flex items-center justify-between gap-4">
        <h1 className="text-2xl font-bold text-brand-900">{he.soldOut.title}</h1>
        <button
          type="button"
          onClick={() => setSelected(selected ? null : new Set())}
          className="min-h-10 rounded-lg border border-stone-300 bg-white px-3 text-sm text-stone-700 hover:bg-stone-100"
        >
          {selected ? he.soldOut.cancelSelect : he.soldOut.selectMany}
        </button>
      </div>
      <input
        type="search"
        aria-label={he.soldOut.search}
        placeholder={he.soldOut.search}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="mb-6 w-full rounded-xl border border-stone-300 bg-white px-4 py-3 text-base outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
      />

      {!data && <LoadState isError={isError} onRetry={() => refetch()} />}
      {data && found.length === 0 && (
        <p className="text-stone-500">{query.trim() ? he.wines.empty : he.soldOut.none}</p>
      )}

      {!selected && soldOut.length > 0 && (
        <section className="mb-8 rounded-xl border border-stone-200 bg-white px-4 py-3">
          <h2 className="font-bold text-stone-700">{he.soldOut.current(soldOut.length)}</h2>
          <ul className="divide-y divide-stone-200">
            {soldOut.map((w) => (
              <li key={w.id} className="flex items-center justify-between gap-4 py-2">
                <div className="min-w-0">
                  <WineName wine={w} />
                  {w.listing.sold_out_at && (
                    <div className="text-sm text-stone-500">
                      {he.soldOut.since}{" "}
                      <span className="num">{formatDate(w.listing.sold_out_at)}</span>
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  aria-label={he.soldOut.backLabel(wineLabel(w))}
                  onClick={() => markBack(w)}
                  className="min-h-11 shrink-0 rounded-lg px-3 text-sm font-medium text-brand-800 hover:bg-brand-50"
                >
                  {he.soldOut.back}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="space-y-6">
        {sections.map((section) => (
          <section key={section}>
            <h2 className="mb-1 border-b border-brand-200 pb-1 text-lg font-bold text-brand-800">
              {section}
            </h2>
            <ul className="divide-y divide-stone-200">
              {available
                .filter((w) => w.listing.section === section)
                .map((w) =>
                  selected ? (
                    <li key={w.id}>
                      <label className="flex min-h-14 items-center gap-3 py-2">
                        <input
                          type="checkbox"
                          checked={selected.has(w.listing.id)}
                          onChange={() => toggle(w.listing.id)}
                          className="size-6 shrink-0 accent-brand-800"
                        />
                        <span>
                          <WineName wine={w} />
                        </span>
                      </label>
                    </li>
                  ) : (
                    <li key={w.id} className="flex min-h-14 items-center justify-between gap-4 py-2">
                      <div className="min-w-0">
                        <WineName wine={w} />
                      </div>
                      <button
                        type="button"
                        aria-label={he.soldOut.markLabel(wineLabel(w))}
                        onClick={() => markOne(w)}
                        className="min-h-11 shrink-0 rounded-lg border border-brand-200 bg-white px-5 font-medium text-brand-800 hover:bg-brand-50 active:bg-brand-100"
                      >
                        {he.soldOut.mark}
                      </button>
                    </li>
                  ),
                )}
            </ul>
          </section>
        ))}
      </div>

      {selected && (
        <div className="fixed inset-x-0 bottom-[calc(3.5rem+env(safe-area-inset-bottom))] z-10 border-t border-stone-200 bg-white px-4 py-3 md:bottom-0 md:ms-60">
          <div className="mx-auto flex max-w-2xl flex-wrap items-center justify-between gap-3">
            <fieldset className="flex items-center gap-4 text-sm">
              <legend className="font-sans float-start me-1 text-stone-600">{he.soldOut.when}</legend>
              {[true, false].map((isYesterday) => (
                <label key={String(isYesterday)} className="flex min-h-10 items-center gap-1.5">
                  <input
                    type="radio"
                    name="sold-out-day"
                    checked={yesterday === isYesterday}
                    onChange={() => setYesterday(isYesterday)}
                    className="size-5 accent-brand-800"
                  />
                  {isYesterday ? he.soldOut.yesterday : he.soldOut.today}
                </label>
              ))}
            </fieldset>
            <button
              type="button"
              disabled={selected.size === 0 || setSoldOut.isPending}
              onClick={markSelected}
              className="min-h-11 rounded-lg bg-brand-800 px-5 font-medium text-white hover:bg-brand-700 disabled:opacity-50"
            >
              {he.soldOut.submitMany(selected.size)}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
