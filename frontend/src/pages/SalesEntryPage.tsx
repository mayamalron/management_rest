import { type FormEvent, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { errorText } from "../api/client";
import { useAddSales, useCanEdit, useWines } from "../api/hooks";
import type { ServingUnit, Wine } from "../api/types";
import { primaryButton } from "../components/buttons";
import { FormError, LoadState, TextField } from "../components/form";
import { Segmented } from "../components/Segmented";
import { useToast } from "../components/toastContext";
import { WineName } from "../components/WineName";
import { WinePicker } from "../components/WinePicker";
import { he } from "../i18n/he";
import { israelDay } from "../lib/format";
import { wineLabel } from "../lib/wines";

const t = he.sales;

interface Line {
  key: number;
  wine: Wine;
  unit: ServingUnit;
  quantity: string;
  /** null = follow the menu price until the user types one. */
  price: string | null;
}

const menuPrice = ({ wine, unit }: Line) =>
  (unit === "bottle" ? wine.listing?.bottle_price : wine.listing?.glass_price)?.replace(/\.00$/, "") ?? "";

export function SalesEntryPage() {
  const canEdit = useCanEdit();
  const { data, isError, refetch } = useWines();
  if (!canEdit) return <Navigate to="/wines" replace />;
  if (!data) return <LoadState isError={isError} onRetry={() => refetch()} />;
  return <SalesEntry wines={data} />;
}

function SalesEntry({ wines }: { wines: Wine[] }) {
  const navigate = useNavigate();
  const toast = useToast();
  const save = useAddSales();
  const [day, setDay] = useState(() => israelDay());
  const [lines, setLines] = useState<Line[]>([]);
  const [submitted, setSubmitted] = useState(false);

  const change = (key: number, changes: Partial<Line>) =>
    setLines(lines.map((l) => (l.key === key ? { ...l, ...changes } : l)));
  const dayError = !day || day > israelDay() ? t.invalidDate : undefined;
  const errors = lines.map((l) => {
    const price = l.price?.trim();
    return {
      quantity: /^[1-9]\d{0,3}$/.test(l.quantity.trim()) ? undefined : t.invalidQuantity,
      price:
        price && !(/^\d{1,7}(\.\d{1,2})?$/.test(price) && Number(price) > 0)
          ? he.wines.invalidPrice
          : undefined,
    };
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitted(true);
    if (dayError || lines.length === 0 || errors.some((x) => x.quantity || x.price)) return;
    save.mutate(
      {
        sold_on: day,
        lines: lines.map((l) => ({
          wine_id: l.wine.id,
          unit: l.unit,
          quantity: Number(l.quantity),
          unit_price: l.price?.trim() || null,
        })),
      },
      {
        onSuccess: () => {
          toast({ text: t.saved });
          navigate("/sales");
        },
      },
    );
  }

  return (
    <div className="mx-auto max-w-2xl">
      <Link to="/sales" className="text-sm text-brand-800 underline">
        {t.back}
      </Link>
      <h1 className="mt-1 mb-4 text-2xl font-bold text-brand-900">{t.enter}</h1>
      <form onSubmit={onSubmit} noValidate className="space-y-5">
        <div className="max-w-56">
          <TextField label={t.date} type="date" value={day} max={israelDay()} onChange={setDay} error={submitted ? dayError : undefined} />
        </div>
        <WinePicker
          label={t.addWine}
          wines={wines}
          value={null}
          onChange={(id) => {
            const wine = wines.find((w) => w.id === id);
            const key = Math.max(0, ...lines.map((l) => l.key)) + 1;
            if (wine) setLines([{ key, wine, unit: "bottle", quantity: "1", price: null }, ...lines]);
          }}
        />
        {lines.length === 0 && <p className="text-stone-500">{t.nothingAdded}</p>}
        <ul className="space-y-3">
          {lines.map((l, i) => (
            <li key={l.key} aria-label={wineLabel(l.wine)} className="space-y-3 rounded-xl border border-stone-200 bg-white p-4">
              <div className="flex items-start justify-between gap-3">
                <span className="min-w-0 font-medium">
                  <WineName wine={l.wine} />
                </span>
                <button
                  type="button"
                  aria-label={t.remove(wineLabel(l.wine))}
                  onClick={() => setLines(lines.filter((x) => x !== l))}
                  className="min-h-8 shrink-0 text-sm text-red-700 underline"
                >
                  {t.delete}
                </button>
              </div>
              <div className="grid items-end gap-3 sm:grid-cols-3">
                <Segmented
                  label={t.unit}
                  value={l.unit}
                  onChange={(unit) => change(l.key, { unit })}
                  options={(["bottle", "glass"] as const).map((u) => ({ value: u, label: t.units[u] }))}
                />
                <TextField label={t.quantity} value={l.quantity} onChange={(quantity) => change(l.key, { quantity })} error={submitted ? errors[i]?.quantity : undefined} inputMode="numeric" />
                <TextField label={t.price} value={l.price ?? menuPrice(l)} placeholder={t.priceHint} onChange={(price) => change(l.key, { price })} error={submitted ? errors[i]?.price : undefined} inputMode="decimal" />
              </div>
            </li>
          ))}
        </ul>
        {save.error && <FormError>{errorText(save.error)}</FormError>}
        <button type="submit" className={primaryButton} disabled={save.isPending || lines.length === 0}>
          {save.isPending ? he.common.saving : t.save}
        </button>
      </form>
    </div>
  );
}
