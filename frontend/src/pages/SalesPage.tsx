import { type ReactNode, useState } from "react";
import { Link, Navigate } from "react-router";
import { errorText } from "../api/client";
import {
  useCanEdit,
  useDashboard,
  useDeleteBatch,
  useRecordBreakage,
  useSaleBatches,
  useSetSoldOut,
  useStockMovements,
  useWines,
} from "../api/hooks";
import type { Dashboard, SaleBatch, Wine, WineFigures } from "../api/types";
import { linkButton, primaryButton, secondaryButton } from "../components/buttons";
import { LoadState, TextField } from "../components/form";
import { Segmented } from "../components/Segmented";
import { useToast } from "../components/toastContext";
import { WineName } from "../components/WineName";
import { he } from "../i18n/he";
import { formatDate, formatILS, formatQuantity } from "../lib/format";
import { matchesWine, wineLabel } from "../lib/wines";

const t = he.sales;
const PERIODS = [7, 30, 90];
const LOW_DAYS = 7;

type View = "top" | "slow" | "stock";
interface Row {
  figures: WineFigures;
  /** Missing if the wine was archived. */
  wine?: Wine;
}

export function SalesPage() {
  const canEdit = useCanEdit();
  if (!canEdit) return <Navigate to="/wines" replace />;
  return <Sales />;
}

function Sales() {
  const [days, setDays] = useState(30);
  const [view, setView] = useState<View>("top");
  const { data, isError, refetch } = useDashboard(days);
  const wines = useWines();

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-brand-900">{t.title}</h1>
        <div className="flex flex-wrap gap-2">
          <Link to="/sales/new" className={primaryButton}>
            {t.enter}
          </Link>
          <Link to="/sales/import" className={secondaryButton}>
            {t.import}
          </Link>
          <Link to="/sales/count" className={secondaryButton}>
            {t.count}
          </Link>
        </div>
      </div>
      {!data || !wines.data ? (
        <LoadState
          isError={isError || wines.isError}
          onRetry={() => void Promise.all([refetch(), wines.refetch()])}
        />
      ) : (
        <>
          <Segmented
            label={t.period}
            value={days}
            onChange={setDays}
            options={PERIODS.map((n) => ({ value: n, label: t.days(n) }))}
          />
          <Totals data={data} />
          <OutOfStock rows={rowsOf(data, wines.data)} />
          <Segmented
            label={t.title}
            value={view}
            onChange={setView}
            options={(["top", "slow", "stock"] as const).map((v) => ({ value: v, label: t.views[v] }))}
          />
          <Figures view={view} data={data} rows={rowsOf(data, wines.data)} />
          <History />
        </>
      )}
    </div>
  );
}

function rowsOf(data: Dashboard, wines: Wine[]): Row[] {
  const byId = new Map(wines.map((w) => [w.id, w]));
  return data.wines.map((figures) => ({ figures, wine: byId.get(figures.wine_id) }));
}

function Totals({ data: d }: { data: Dashboard }) {
  const stats = [
    [t.revenue, formatILS(d.revenue)],
    [t.soldBottles, formatQuantity(d.bottles)],
    [t.soldGlasses, formatQuantity(d.glasses)],
    [t.inStock, formatQuantity(d.stock_bottles)],
    [t.stockValue, formatILS(d.stock_value)],
  ] as const;
  const sold = Number(d.bottles) !== 0 || Number(d.glasses) !== 0;
  return (
    <div>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        {stats.map(([label, value]) => (
          <div key={label} className="rounded-xl border border-stone-200 bg-white px-4 py-3">
            <dt className="text-sm text-stone-500">{label}</dt>
            <dd className="text-xl font-bold text-brand-900">
              <span className="num">{value}</span>
            </dd>
          </div>
        ))}
      </dl>
      <div className="mt-2 space-y-1 text-sm text-stone-600">
        {d.data_from && sold && <p>{t.dataFrom(formatDate(d.data_from))}</p>}
        {d.uncounted > 0 && (
          <p>
            {t.uncounted(d.uncounted)}{" "}
            <Link to="/sales/count" className="text-brand-800 underline">
              {t.count}
            </Link>
          </p>
        )}
        {d.without_cost > 0 && <p>{t.withoutCost(d.without_cost)}</p>}
      </div>
    </div>
  );
}

const Name = ({ row }: { row: Row }) =>
  row.wine ? <WineName wine={row.wine} /> : <bdi>{row.figures.name}</bdi>;

/** The stock says these are gone; a person decides whether to take them off the menu. */
function OutOfStock({ rows }: { rows: Row[] }) {
  const toast = useToast();
  const setSoldOut = useSetSoldOut();
  const gone = rows.filter(
    ({ figures: f, wine: w }) =>
      f.stock != null && Number(f.stock) <= 0 && w?.listing?.is_active && !w.listing.sold_out,
  );
  if (gone.length === 0) return null;
  const mark = (wine: Wine) =>
    setSoldOut
      .mutateAsync({ listingIds: [wine.listing!.id], soldOut: true })
      .then(() => toast({ text: he.soldOut.marked(wineLabel(wine)) }))
      .catch((e: unknown) => toast({ text: errorText(e), error: true }));
  return (
    <section className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3">
      <h2 className="font-bold text-amber-900">{t.outOfStock}</h2>
      <ul>
        {gone.map((row) => (
          <li key={row.figures.wine_id} className="flex items-center justify-between gap-4">
            <span className="min-w-0">
              <Name row={row} />
            </span>
            <button type="button" className={`${linkButton} shrink-0`} onClick={() => mark(row.wine!)}>
              {he.soldOut.mark}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

const List = ({ children }: { children: ReactNode }) => (
  <ul className="divide-y divide-stone-200 rounded-xl border border-stone-200 bg-white">{children}</ul>
);

function amounts(bottles: string, glasses: string): string {
  const parts = [];
  if (Number(bottles) !== 0) parts.push(t.bottles(formatQuantity(bottles)));
  if (Number(glasses) !== 0) parts.push(t.glasses(formatQuantity(glasses)));
  return parts.join(" · ");
}

function Figures({ view, data, rows }: { view: View; data: Dashboard; rows: Row[] }) {
  if (view === "stock") return <Stock rows={rows} />;
  if (view === "slow") return <Slow days={data.days} rows={rows} />;
  const sold = rows
    .filter(({ figures: f }) => Number(f.bottles) !== 0 || Number(f.glasses) !== 0)
    .sort((a, b) => Number(b.figures.revenue) - Number(a.figures.revenue));
  if (sold.length === 0)
    return (
      <p className="text-stone-500">
        {rows.some((r) => r.figures.last_sold_on) ? t.noneSold : t.noData}
      </p>
    );
  return (
    <List>
      {sold.map((row) => (
        <li key={row.figures.wine_id} className="flex items-center justify-between gap-4 px-4 py-3">
          <div className="min-w-0">
            <Name row={row} />
            <div className="text-sm text-stone-500">
              {amounts(row.figures.bottles, row.figures.glasses)}
            </div>
          </div>
          <span className="num shrink-0 font-medium">{formatILS(row.figures.revenue)}</span>
        </li>
      ))}
    </List>
  );
}

function Slow({ days, rows }: { days: number; rows: Row[] }) {
  const slow = rows
    .filter((r) => r.figures.slow)
    // Money standing still first.
    .sort((a, b) => Number(b.figures.stock_value ?? 0) - Number(a.figures.stock_value ?? 0));
  return (
    <div>
      <p className="mb-3 text-sm text-stone-500">{t.slowHint(days)}</p>
      {slow.length === 0 ? (
        <p className="text-stone-500">
          {rows.some((r) => r.figures.last_sold_on) ? t.noneSlow : t.noData}
        </p>
      ) : (
        <List>
          {slow.map((row) => {
            const { figures: f } = row;
            return (
              <li key={f.wine_id} className="flex items-center justify-between gap-4 px-4 py-3">
                <div className="min-w-0">
                  <Name row={row} />
                  <div className="text-sm text-stone-500">
                    {f.last_sold_on ? (
                      <>
                        {t.lastSold} <span className="num">{formatDate(f.last_sold_on)}</span>
                      </>
                    ) : (
                      t.neverSold
                    )}
                  </div>
                </div>
                <div className="shrink-0 text-end text-sm">
                  {f.stock != null && <div>{t.bottles(formatQuantity(f.stock))}</div>}
                  <div className="num text-stone-500">{formatILS(f.stock_value)}</div>
                </div>
              </li>
            );
          })}
        </List>
      )}
    </div>
  );
}

function Stock({ rows }: { rows: Row[] }) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const shown = rows
    .filter(
      ({ figures: f, wine: w }) =>
        w && (f.stock != null || w.listing?.is_active) && matchesWine(w, query),
    )
    // What runs out first on top; unknown stock last.
    .sort((a, b) => urgency(a.figures) - urgency(b.figures));
  return (
    <div className="space-y-3">
      <TextField
        label={he.wines.search}
        type="search"
        value={query}
        onChange={setQuery}
        autoComplete="off"
      />
      {shown.length === 0 && <p className="text-stone-500">{he.wines.empty}</p>}
      <List>
        {shown.map((row) => (
          <StockRow
            key={row.figures.wine_id}
            row={row}
            open={open === row.figures.wine_id}
            onToggle={() => setOpen(open === row.figures.wine_id ? null : row.figures.wine_id)}
          />
        ))}
      </List>
    </div>
  );
}

function urgency(f: WineFigures): number {
  if (f.stock == null) return Infinity;
  if (Number(f.stock) <= 0) return -1;
  return f.days_left ?? 100_000;
}

function StockRow({ row, open, onToggle }: { row: Row; open: boolean; onToggle: () => void }) {
  const { figures: f } = row;
  const known = f.stock != null;
  const negative = known && Number(f.stock) < 0;
  const low = known && (Number(f.stock) <= 0 || (f.days_left != null && f.days_left <= LOW_DAYS));
  return (
    <li>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-4 px-4 py-3 text-start hover:bg-stone-50"
      >
        <div className="min-w-0">
          <Name row={row} />
          <div className={`text-sm ${low ? "font-medium text-amber-800" : "text-stone-500"}`}>
            {negative ? t.checkStock : f.days_left != null && t.daysLeft(f.days_left)}
          </div>
        </div>
        <div className="shrink-0 text-end">
          {known ? (
            <>
              <div className="num font-medium">{formatQuantity(f.stock!)}</div>
              <div className="num text-sm text-stone-500">{formatILS(f.stock_value)}</div>
            </>
          ) : (
            <span className="text-sm text-stone-500">{t.unknownStock}</span>
          )}
        </div>
      </button>
      {open && <StockDetails figures={f} />}
    </li>
  );
}

function StockDetails({ figures: f }: { figures: WineFigures }) {
  const toast = useToast();
  const { data, isError, refetch } = useStockMovements(f.wine_id);
  const breakage = useRecordBreakage();
  const [bottles, setBottles] = useState("1");
  const [note, setNote] = useState("");
  const valid = /^\d{1,4}(\.\d{1,2})?$/.test(bottles.trim()) && Number(bottles) > 0;

  const record = () =>
    breakage
      .mutateAsync({ wine_id: f.wine_id, bottles: bottles.trim(), note })
      .then(() => {
        setBottles("1");
        setNote("");
        toast({ text: t.breakageSaved });
      })
      .catch((e: unknown) => toast({ text: errorText(e), error: true }));

  return (
    <div className="space-y-4 bg-stone-50 px-4 py-3 text-sm">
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
      {f.stock != null && (
        <fieldset>
          <legend className="mb-2 font-bold text-brand-800">{t.breakage}</legend>
          <div className="flex items-end gap-2">
            <div className="w-24">
              <TextField label={t.breakageBottles} value={bottles} onChange={setBottles} inputMode="decimal" />
            </div>
            <div className="min-w-0 flex-1">
              <TextField label={t.breakageNote} hint={he.wines.optional} value={note} onChange={setNote} maxLength={200} />
            </div>
            <button type="button" className={secondaryButton} disabled={!valid || breakage.isPending} onClick={record}>
              {t.record}
            </button>
          </div>
        </fieldset>
      )}
    </div>
  );
}

function History() {
  const { data } = useSaleBatches();
  if (!data?.length) return null;
  return (
    <section>
      <h2 className="mb-2 text-lg font-bold text-brand-800">{t.history}</h2>
      <List>
        {data.map((b) => (
          <Batch key={b.id} batch={b} />
        ))}
      </List>
    </section>
  );
}

function Batch({ batch: b }: { batch: SaleBatch }) {
  const toast = useToast();
  const remove = useDeleteBatch();
  const [asked, setAsked] = useState(false);
  const onClick = () => {
    if (!asked) return setAsked(true);
    remove
      .mutateAsync(b.id)
      .then(() => toast({ text: t.deleted }))
      .catch((e: unknown) => toast({ text: errorText(e), error: true }));
  };
  return (
    <li className="flex items-center justify-between gap-4 px-4 py-3">
      <div className="min-w-0">
        <div>
          <span className="num font-medium">{formatDate(b.first_day)}</span>
          {b.last_day !== b.first_day && (
            <>
              {" – "}
              <span className="num font-medium">{formatDate(b.last_day)}</span>
            </>
          )}
          {" · "}
          <bdi>{b.source === "manual" ? t.manual : (b.filename ?? t.import)}</bdi>
        </div>
        <div className="text-sm text-stone-500">
          {amounts(b.bottles, b.glasses)} · <span className="num">{formatILS(b.total)}</span>
        </div>
      </div>
      <button
        type="button"
        onClick={onClick}
        onBlur={() => setAsked(false)}
        disabled={remove.isPending}
        className="min-h-10 shrink-0 text-sm text-red-700 underline disabled:opacity-60"
      >
        {asked ? t.confirmDelete : t.delete}
      </button>
    </li>
  );
}
