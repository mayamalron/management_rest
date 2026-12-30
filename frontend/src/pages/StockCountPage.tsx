import { type FormEvent, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { errorText } from "../api/client";
import { useCanEdit, useCountStock, useDashboard, useMe, useWines } from "../api/hooks";
import { COLOR_ORDER, type Wine } from "../api/types";
import { primaryButton } from "../components/buttons";
import { FormError, LoadState, TextField } from "../components/form";
import { useToast } from "../components/toastContext";
import { WineName } from "../components/WineName";
import { he } from "../i18n/he";
import { formatDate, formatQuantity } from "../lib/format";
import { matchesWine, wineLabel } from "../lib/wines";

const t = he.sales;
type Counts = Record<string, string>;
const isCount = (v: string) => /^\d{1,5}(\.\d{1,2})?$/.test(v.trim());

/** Kept on the device: counting a cellar takes a while, and phones drop background tabs. */
function readDraft(key: string): Counts {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(key) ?? "{}");
    if (typeof value !== "object" || value === null) return {};
    return Object.fromEntries(
      Object.entries(value).filter((e): e is [string, string] => typeof e[1] === "string"),
    );
  } catch {
    return {};
  }
}

function writeDraft(key: string, counts: Counts) {
  try {
    if (Object.keys(counts).length > 0) localStorage.setItem(key, JSON.stringify(counts));
    else localStorage.removeItem(key);
  } catch {
    // Private browsing or a full disk: the counts just aren't kept.
  }
}

export function StockCountPage() {
  const canEdit = useCanEdit();
  const { data: me } = useMe();
  const { data, isError, refetch } = useWines();
  if (!canEdit) return <Navigate to="/wines" replace />;
  if (!data || !me) return <LoadState isError={isError} onRetry={() => refetch()} />;
  return <StockCount wines={data} draftKey={`stock-count-${me.restaurant.id}`} />;
}

function StockCount({ wines, draftKey }: { wines: Wine[]; draftKey: string }) {
  const navigate = useNavigate();
  const toast = useToast();
  const save = useCountStock();
  const { data: dashboard } = useDashboard(30);
  const [query, setQuery] = useState("");
  const [counts, setCounts] = useState(() => readDraft(draftKey));
  const [submitted, setSubmitted] = useState(false);

  const change = (id: string, value: string) => {
    const next = { ...counts, [id]: value };
    if (!value.trim()) delete next[id];
    setCounts(next);
    writeDraft(draftKey, next);
  };
  const filled = wines.filter((w) => counts[w.id] !== undefined);
  const invalid = filled.filter((w) => !isCount(counts[w.id]!));
  const figures = new Map(dashboard?.wines.map((f) => [f.wine_id, f]));
  const shown = wines.filter((w) => matchesWine(w, query));

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitted(true);
    if (invalid.length > 0) return setQuery("");
    save.mutate(
      filled.map((w) => ({ wine_id: w.id, bottles: counts[w.id]!.trim() })),
      {
        onSuccess: () => {
          writeDraft(draftKey, {});
          toast({ text: t.countSaved });
          navigate("/sales");
        },
      },
    );
  }

  return (
    <form onSubmit={onSubmit} noValidate className="mx-auto max-w-2xl pb-24">
      <Link to="/sales" className="text-sm text-brand-800 underline">
        {t.back}
      </Link>
      <h1 className="mt-1 mb-2 text-2xl font-bold text-brand-900">{t.count}</h1>
      <p className="mb-4 text-sm text-stone-500">{t.countHint}</p>
      <TextField label={he.wines.search} type="search" value={query} onChange={setQuery} autoComplete="off" />
      {shown.length === 0 && <p className="mt-4 text-stone-500">{he.wines.empty}</p>}
      {COLOR_ORDER.map((color) => {
        const group = shown.filter((w) => w.color === color);
        if (group.length === 0) return null;
        return (
          <section key={color} className="mt-5">
            <h2 className="mb-2 text-lg font-bold text-brand-800">{he.colors[color]}</h2>
            <ul className="divide-y divide-stone-200 rounded-xl border border-stone-200 bg-white">
              {group.map((w) => {
                const f = figures.get(w.id);
                const value = counts[w.id] ?? "";
                const bad = submitted && value !== "" && !isCount(value);
                return (
                  <li key={w.id} className="flex items-center justify-between gap-4 px-4 py-2">
                    <div className="min-w-0">
                      <WineName wine={w} />
                      {f?.stock != null && (
                        <div className="text-sm text-stone-500">
                          {t.systemStock}: <span className="num">{formatQuantity(f.stock)}</span>
                          {f.counted_on && (
                            <>
                              {" · "}
                              {t.countedOn}
                              <span className="num">{formatDate(f.counted_on)}</span>
                            </>
                          )}
                        </div>
                      )}
                    </div>
                    <input
                      aria-label={t.countLabel(wineLabel(w))}
                      aria-invalid={bad || undefined}
                      inputMode="decimal"
                      value={value}
                      onChange={(e) => change(w.id, e.target.value)}
                      className={`num w-20 shrink-0 rounded-lg border px-3 py-2.5 text-center text-base outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100 ${
                        bad ? "border-red-600" : "border-stone-300"
                      }`}
                    />
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
      <div className="fixed inset-x-0 bottom-14 z-10 border-t border-stone-200 bg-white/95 px-4 py-3 md:start-60 md:bottom-0">
        <div className="mx-auto max-w-2xl space-y-2">
          {submitted && invalid.length > 0 && <FormError>{t.invalidCount}</FormError>}
          {save.error && <FormError>{errorText(save.error)}</FormError>}
          <button type="submit" className={`${primaryButton} w-full`} disabled={save.isPending || filled.length === 0}>
            {save.isPending ? he.common.saving : t.saveCount(filled.length)}
          </button>
        </div>
      </div>
    </form>
  );
}
