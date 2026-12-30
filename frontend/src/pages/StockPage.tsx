import { type ReactNode, useState } from "react";
import { Link } from "react-router";
import { errorText } from "../api/client";
import {
  useCanEdit,
  useCountStock,
  useDashboard,
  useRecordBreakage,
  useSetSoldOut,
  useStock,
  useStockMovements,
  useWines,
} from "../api/hooks";
import type { StockLevel, Wine } from "../api/types";
import { linkButton, secondaryButton } from "../components/buttons";
import { LoadState, TextField } from "../components/form";
import { useToast } from "../components/toastContext";
import { WineGroups } from "../components/WineGroups";
import { WineName } from "../components/WineName";
import { he } from "../i18n/he";
import { formatDate, formatILS, formatQuantity, israelDay } from "../lib/format";
import { type ListedWine, matchesWine, wineLabel } from "../lib/wines";

const t = he.stock;
const LOW_DAYS = 7;

const isListed = (w: Wine): w is ListedWine => w.listing?.is_active ?? false;
const isAvailable = (w: Wine): w is ListedWine => isListed(w) && !w.listing.sold_out;

/**
 * How many bottles there are of each wine, and which wines are sold out.
 * Used on a phone during service: one tap marks a wine sold out, with undo.
 * "Select many" records several at once, by default as sold out yesterday.
 */
export function StockPage() {
  const wines = useWines();
  const stock = useStock();
  const canEdit = useCanEdit();
  // Costs and sales pace are not for staff.
  const { data: dashboard } = useDashboard(30, canEdit);
  const setSoldOut = useSetSoldOut();
  const toast = useToast();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  /** Selected listing ids, or null when not selecting. */
  const [selected, setSelected] = useState<ReadonlySet<string> | null>(null);
  const [yesterday, setYesterday] = useState(true);

  const found = (wines.data ?? []).filter((w) => matchesWine(w, query));
  const soldOut = found.filter(isListed).filter((w) => w.listing.sold_out);
  const others = found.filter((w) => !isListed(w) || !w.listing.sold_out);
  const available = found.filter(isAvailable);
  // The stock says these are gone; a person decides whether to take them off the menu.
  const gone = available.filter((w) => Number(stock.data?.get(w.id)?.bottles ?? 1) <= 0);
  const daysLeft = new Map(dashboard?.wines.map((f) => [f.wine_id, f.days_left]));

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

  const row = (w: Wine, note: ReactNode, action: ReactNode) => (
    <StockRow
      wine={w}
      level={stock.data?.get(w.id)}
      canEdit={canEdit && stock.data !== undefined}
      open={open === w.id}
      onToggle={() => setOpen(open === w.id ? null : w.id)}
      note={note}
      action={action}
    />
  );

  return (
    <div className={`mx-auto max-w-2xl ${selected ? "pb-32" : ""}`}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-brand-900">{t.title}</h1>
        <div className="flex gap-2">
          {canEdit && !selected && (
            <Link to="/stock/count" className={toolButton}>
              {t.count}
            </Link>
          )}
          <button
            type="button"
            onClick={() => setSelected(selected ? null : new Set())}
            className={toolButton}
          >
            {selected ? he.soldOut.cancelSelect : he.soldOut.selectMany}
          </button>
        </div>
      </div>
      {dashboard && !selected && (
        <div className="mb-4 space-y-1 text-sm text-stone-600">
          <p>
            {t.inStock}: <span className="num font-medium">{formatQuantity(dashboard.stock_bottles)}</span>
            {" · "}
            {t.stockValue}: <span className="num font-medium">{formatILS(dashboard.stock_value)}</span>
          </p>
          {dashboard.uncounted > 0 && <p>{t.uncounted(dashboard.uncounted)}</p>}
          {dashboard.without_cost > 0 && <p>{t.withoutCost(dashboard.without_cost)}</p>}
        </div>
      )}
      <input
        type="search"
        aria-label={he.wines.search}
        placeholder={he.wines.search}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="w-full rounded-xl border border-stone-300 bg-white px-4 py-3 text-base outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
      />
      <p className="mt-2 mb-6 text-sm text-stone-500">{canEdit && !selected && t.hint}</p>

      {!wines.data && <LoadState isError={wines.isError} onRetry={() => wines.refetch()} />}
      {stock.isError && <LoadState isError onRetry={() => stock.refetch()} />}
      {wines.data && (selected ? available : found).length === 0 && (
        <p className="text-stone-500">{query.trim() ? he.wines.empty : he.soldOut.none}</p>
      )}

      {!selected && gone.length > 0 && (
        <section className="mb-6 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3">
          <h2 className="font-bold text-amber-900">{t.outOfStock}</h2>
          <ul>
            {gone.map((w) => (
              <li key={w.id} className="flex items-center justify-between gap-4">
                <span className="min-w-0">
                  <WineName wine={w} />
                </span>
                <button type="button" className={`${linkButton} shrink-0`} onClick={() => markOne(w)}>
                  {he.soldOut.mark}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {!selected && soldOut.length > 0 && (
        <section className="mb-8 rounded-xl border border-stone-200 bg-white px-4 py-3">
          <h2 className="font-bold text-stone-700">{he.soldOut.current(soldOut.length)}</h2>
          <ul className="divide-y divide-stone-200">
            {soldOut.map((w) => (
              <li key={w.id}>
                {row(
                  w,
                  w.listing.sold_out_at && (
                    <>
                      {he.soldOut.since}{" "}
                      <span className="num">{formatDate(w.listing.sold_out_at)}</span>
                    </>
                  ),
                  <button
                    type="button"
                    aria-label={he.soldOut.backLabel(wineLabel(w))}
                    onClick={() => markBack(w)}
                    className="min-h-11 shrink-0 rounded-lg px-2 text-sm font-medium text-brand-800 hover:bg-brand-50"
                  >
                    {he.soldOut.back}
                  </button>,
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {selected ? (
        <WineGroups wines={available}>
          {(w) => {
            const id = w.listing!.id;
            return (
              <label className="flex min-h-14 items-center gap-3 py-2">
                <input
                  type="checkbox"
                  checked={selected.has(id)}
                  onChange={() => toggle(id)}
                  className="size-6 shrink-0 accent-brand-800"
                />
                <span>
                  <WineName wine={w} />
                </span>
              </label>
            );
          }}
        </WineGroups>
      ) : (
        <WineGroups wines={others}>
          {(w) =>
            row(
              w,
              <Note level={stock.data?.get(w.id)} days={daysLeft.get(w.id)} onMenu={isListed(w)} />,
              isAvailable(w) && (
                <button
                  type="button"
                  aria-label={he.soldOut.markLabel(wineLabel(w))}
                  onClick={() => markOne(w)}
                  className="min-h-11 shrink-0 rounded-lg border border-brand-200 bg-white px-4 font-medium text-brand-800 hover:bg-brand-50 active:bg-brand-100"
                >
                  {he.soldOut.mark}
                </button>
              ),
            )
          }
        </WineGroups>
      )}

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

const toolButton =
  "inline-flex min-h-10 items-center rounded-lg border border-stone-300 bg-white px-3 text-sm text-stone-700 hover:bg-stone-100";

function Note({
  level,
  days,
  onMenu,
}: {
  level?: StockLevel;
  days?: number | null;
  onMenu: boolean;
}) {
  if (level && Number(level.bottles) < 0)
    return <span className="font-medium text-amber-800">{t.checkStock}</span>;
  if (!onMenu) return t.offMenu;
  // At zero the box above already says it.
  if (!level || Number(level.bottles) === 0 || days == null) return null;
  return (
    <span className={days <= LOW_DAYS ? "font-medium text-amber-800" : ""}>{t.daysLeft(days)}</span>
  );
}

function StockRow({
  wine,
  level,
  canEdit,
  open,
  onToggle,
  note,
  action,
}: {
  wine: Wine;
  level?: StockLevel;
  canEdit: boolean;
  open: boolean;
  onToggle: () => void;
  note: ReactNode;
  action: ReactNode;
}) {
  const amount = level ? formatQuantity(level.bottles) : "–";
  return (
    <div className="py-2">
      <div className="flex min-h-12 items-center gap-3">
        <div className="min-w-0 flex-1">
          <WineName wine={wine} />
          <div className="text-sm text-stone-500">{note}</div>
        </div>
        {canEdit ? (
          <button
            type="button"
            aria-label={`${t.update(wineLabel(wine))} (${level ? amount : t.unknownStock})`}
            aria-expanded={open}
            onClick={onToggle}
            className={`num min-h-11 min-w-14 shrink-0 rounded-lg border px-2 text-lg font-bold ${
              open ? "border-brand-600 bg-brand-50" : "border-stone-300 bg-white hover:bg-stone-100"
            } ${level ? "text-brand-900" : "text-stone-400"}`}
          >
            {amount}
          </button>
        ) : (
          <span className="num min-w-10 shrink-0 text-center text-lg font-bold text-brand-900">
            {amount}
          </span>
        )}
        {action}
      </div>
      {open && canEdit && <StockDetails wineId={wine.id} level={level} onSaved={onToggle} />}
    </div>
  );
}

const isAmount = (v: string) => /^\d{1,5}(\.\d{1,2})?$/.test(v.trim());

function StockDetails({
  wineId,
  level,
  onSaved,
}: {
  wineId: string;
  level?: StockLevel;
  onSaved: () => void;
}) {
  const toast = useToast();
  const { data, isError, refetch } = useStockMovements(wineId);
  const count = useCountStock();
  const breakage = useRecordBreakage();
  const [now, setNow] = useState("");
  const [broken, setBroken] = useState("1");
  const [note, setNote] = useState("");
  const fail = (e: unknown) => toast({ text: errorText(e), error: true });

  const saveCount = () =>
    count.mutateAsync([{ wine_id: wineId, bottles: now.trim() }]).then(() => {
      toast({ text: t.updated });
      onSaved();
    }, fail);
  const saveBreakage = () =>
    breakage.mutateAsync({ wine_id: wineId, bottles: broken.trim(), note }).then(() => {
      setBroken("1");
      setNote("");
      toast({ text: t.breakageSaved });
    }, fail);

  return (
    <div className="mt-2 space-y-5 rounded-xl border border-stone-200 bg-white p-4 text-sm">
      <form
        className="flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (isAmount(now)) void saveCount();
        }}
      >
        <div className="min-w-0 flex-1">
          <TextField label={t.now} value={now} onChange={setNow} inputMode="decimal" autoFocus />
        </div>
        <button
          type="submit"
          disabled={!isAmount(now) || count.isPending}
          className="min-h-11 rounded-lg bg-brand-800 px-5 font-medium text-white hover:bg-brand-700 disabled:opacity-60"
        >
          {he.common.save}
        </button>
      </form>
      {level && (
        <fieldset>
          <legend className="mb-2 font-bold text-brand-800">{t.breakage}</legend>
          <div className="flex items-end gap-2">
            <div className="w-20">
              <TextField label={t.breakageBottles} value={broken} onChange={setBroken} inputMode="decimal" />
            </div>
            <div className="min-w-0 flex-1">
              <TextField label={t.breakageNote} hint={he.wines.optional} value={note} onChange={setNote} maxLength={200} />
            </div>
            <button
              type="button"
              className={`${secondaryButton} px-4!`}
              disabled={!isAmount(broken) || Number(broken) === 0 || breakage.isPending}
              onClick={saveBreakage}
            >
              {t.record}
            </button>
          </div>
        </fieldset>
      )}
      <section>
        <h3 className="font-bold text-brand-800">{t.movements}</h3>
        {!data ? (
          <LoadState isError={isError} onRetry={() => refetch()} />
        ) : data.length === 0 ? (
          <p className="text-stone-500">{t.noMovements}</p>
        ) : (
          <ul>
            {data.map((m) => (
              <li key={m.id} className="flex justify-between gap-4 py-1">
                <span className="min-w-0">
                  <span className="num text-stone-500">{formatDate(m.moved_at)}</span>{" "}
                  {t.movementTypes[m.movement_type]}
                  {m.reference && m.movement_type !== "adjustment" && (
                    <>
                      {" · "}
                      <bdi>{m.reference}</bdi>
                    </>
                  )}
                </span>
                <span className="num" dir="ltr">
                  {Number(m.quantity_delta) > 0 && "+"}
                  {formatQuantity(m.quantity_delta)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
