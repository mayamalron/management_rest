import { type FormEvent, useState } from "react";
import { Link, Navigate } from "react-router";
import { errorText } from "../api/client";
import { useCanEdit, usePricing, useSavePricingSettings, useWines } from "../api/hooks";
import type { PriceRounding, PricingOverview, PricingSettings, Wine, WinePricing } from "../api/types";
import { secondaryButton } from "../components/buttons";
import { CostForm } from "../components/CostForm";
import { FormActions, FormError, LoadState, SelectField, TextField } from "../components/form";
import { Segmented } from "../components/Segmented";
import { useToast } from "../components/toastContext";
import { WineGroups } from "../components/WineGroups";
import { WineName } from "../components/WineName";
import { he } from "../i18n/he";
import { formatILS, formatQuantity } from "../lib/format";
import { matchesWine } from "../lib/wines";

const t = he.pricing;
type View = "check" | "noCost" | "all";

export function PricingPage() {
  const canEdit = useCanEdit();
  const wines = useWines();
  const pricing = usePricing();
  if (!canEdit) return <Navigate to="/wines" replace />;
  if (!wines.data || !pricing.data)
    return (
      <LoadState
        isError={wines.isError || pricing.isError}
        onRetry={() => {
          void wines.refetch();
          void pricing.refetch();
        }}
      />
    );
  return <Pricing wines={wines.data} pricing={pricing.data} />;
}

const flagsOf = (p?: WinePricing) => [...new Set([...(p?.bottle.flags ?? []), ...(p?.glass.flags ?? [])])];

function Pricing({ wines, pricing }: { wines: Wine[]; pricing: PricingOverview }) {
  const byWine = new Map(pricing.wines.map((p) => [p.wine_id, p]));
  const listed = wines.filter((w) => w.listing?.is_active);
  const groups: Record<View, Wine[]> = {
    check: listed.filter((w) => flagsOf(byWine.get(w.id)).length > 0),
    noCost: listed.filter((w) => !byWine.get(w.id)?.unit_cost),
    all: wines,
  };
  const [chosen, setView] = useState<View | null>(null);
  const view = chosen ?? (groups.check.length ? "check" : groups.noCost.length ? "noCost" : "all");
  const [query, setQuery] = useState("");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const found = groups[view].filter((w) => matchesWine(w, query));

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-brand-900">{t.title}</h1>
        <div className="flex flex-wrap gap-2">
          <Link to="/pricing/competitors" className={`${secondaryButton} px-3! py-2! text-sm`}>
            {t.competitors}
          </Link>
          <button
            type="button"
            aria-expanded={settingsOpen}
            onClick={() => setSettingsOpen(!settingsOpen)}
            className={`${secondaryButton} px-3! py-2! text-sm`}
          >
            {t.settings}
          </button>
        </div>
      </div>
      {settingsOpen && <Settings pricing={pricing} onDone={() => setSettingsOpen(false)} />}
      <Segmented
        label={t.show}
        value={view}
        onChange={setView}
        options={[
          { value: "check", label: t.views.check(groups.check.length) },
          { value: "noCost", label: t.views.noCost(groups.noCost.length) },
          { value: "all", label: t.views.all },
        ]}
      />
      {view === "noCost" && groups.noCost.length > 0 && (
        <p className="text-sm text-stone-600">{t.noCostHint}</p>
      )}
      <input
        type="search"
        aria-label={he.wines.search}
        placeholder={he.wines.search}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="w-full rounded-xl border border-stone-300 bg-white px-4 py-3 text-base outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
      />
      {found.length === 0 && (
        <p className="text-stone-500">
          {query.trim() || view === "all" ? he.wines.empty : view === "check" ? t.nothingToCheck : t.allHaveCost}
        </p>
      )}
      <WineGroups wines={found}>
        {(w) => (
          <div className="flex min-h-14 items-center justify-between gap-4 py-2">
            <Link to={`/pricing/${w.id}`} className="min-w-0 flex-1 rounded-lg hover:text-brand-800">
              <WineName wine={w} />
              <Summary wine={w} pricing={byWine.get(w.id)} />
            </Link>
            {view === "noCost" && <CostForm wine={w} />}
          </div>
        )}
      </WineGroups>
    </div>
  );
}

function Summary({ wine, pricing }: { wine: Wine; pricing?: WinePricing }) {
  const units = (["bottle", "glass"] as const).filter((u) => pricing?.[u].price);
  const flags = flagsOf(pricing);
  return (
    <span className="block text-sm text-stone-500">
      {units.map((u) => {
        const f = pricing![u];
        return (
          <span key={u} className="block">
            {he.sales.units[u]} <span className="num text-stone-700">{formatILS(f.price)}</span>
            {f.margin_percent && (
              <>
                {" · "}
                {t.margin} <span className="num" dir="ltr">{formatQuantity(f.margin_percent)}%</span>
              </>
            )}
            {f.markup && (
              <>
                {" · "}
                <span className="num">{t.times(formatQuantity(f.markup))}</span>
              </>
            )}
          </span>
        );
      })}
      {!wine.listing?.is_active && <span className="block">{t.offMenu}</span>}
      {pricing && !pricing.unit_cost && <span className="block">{t.costMissing}</span>}
      {flags.length > 0 && (
        <span className="block font-medium text-amber-800">{flags.map((f) => t.flags[f]).join(" · ")}</span>
      )}
    </span>
  );
}

function Settings({ pricing, onDone }: { pricing: PricingOverview; onDone: () => void }) {
  const toast = useToast();
  const save = useSavePricingSettings();
  const s = pricing.settings;
  const [target, setTarget] = useState(formatQuantity(s.target_margin_percent));
  const [gap, setGap] = useState(String(s.competitor_gap_percent));
  const [rounding, setRounding] = useState<PriceRounding>(s.rounding);
  const badTarget = !/^\d{1,2}(\.\d)?$/.test(target.trim()) || Number(target) > 95;
  const badGap = !/^\d{1,3}$/.test(gap.trim()) || Number(gap) < 1 || Number(gap) > 200;

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (badTarget || badGap) return;
    const body: PricingSettings = {
      target_margin_percent: target.trim(),
      competitor_gap_percent: Number(gap),
      rounding,
    };
    save.mutate(body, {
      onSuccess: () => {
        toast({ text: t.settingsSaved });
        onDone();
      },
    });
  }

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4 rounded-xl border border-stone-200 bg-white p-4">
      <div className="grid items-end gap-4 sm:grid-cols-3">
        <TextField label={t.target} value={target} onChange={setTarget} inputMode="decimal" error={badTarget ? t.invalidTarget : undefined} />
        <TextField label={t.gap} value={gap} onChange={setGap} inputMode="numeric" error={badGap ? t.invalidGap : undefined} />
        <SelectField
          label={t.rounding}
          value={rounding}
          onChange={setRounding}
          options={(Object.keys(t.roundings) as PriceRounding[]).map((r) => ({ value: r, label: t.roundings[r] }))}
        />
      </div>
      <p className="text-sm text-stone-500">
        {t.explain(formatQuantity(pricing.vat_percent), formatQuantity(pricing.glasses_per_bottle))}
      </p>
      {save.error && <FormError>{errorText(save.error)}</FormError>}
      <FormActions saving={save.isPending} onCancel={onDone} />
    </form>
  );
}
