import { type ReactNode, useState } from "react";
import { Link, Navigate } from "react-router";
import { errorText } from "../api/client";
import {
  useCanEdit,
  useDashboard,
  useDeleteBatch,
  useSaleBatches,
  useWines,
} from "../api/hooks";
import type { Dashboard, SaleBatch, Wine, WineFigures } from "../api/types";
import { primaryButton, secondaryButton } from "../components/buttons";
import { LoadState } from "../components/form";
import { Segmented } from "../components/Segmented";
import { useToast } from "../components/toastContext";
import { WineName } from "../components/WineName";
import { he } from "../i18n/he";
import { formatDate, formatILS, formatQuantity } from "../lib/format";

const t = he.sales;
const PERIODS = [7, 30, 90];

type View = "top" | "slow";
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
          <Segmented
            label={t.show}
            value={view}
            onChange={setView}
            options={(["top", "slow"] as const).map((v) => ({ value: v, label: t.views[v] }))}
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
  ] as const;
  const sold = Number(d.bottles) !== 0 || Number(d.glasses) !== 0;
  return (
    <div>
      <dl className="grid grid-cols-3 gap-3">
        {stats.map(([label, value]) => (
          <div key={label} className="rounded-xl border border-stone-200 bg-white px-4 py-3">
            <dt className="text-sm text-stone-500">{label}</dt>
            <dd className="text-xl font-bold text-brand-900">
              <span className="num">{value}</span>
            </dd>
          </div>
        ))}
      </dl>
      {d.data_from && sold && (
        <p className="mt-2 text-sm text-stone-600">{t.dataFrom(formatDate(d.data_from))}</p>
      )}
    </div>
  );
}

const Name = ({ row }: { row: Row }) =>
  row.wine ? <WineName wine={row.wine} /> : <bdi>{row.figures.name}</bdi>;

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
