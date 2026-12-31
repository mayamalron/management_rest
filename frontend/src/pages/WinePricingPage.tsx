import { type ReactNode, useState } from "react";
import { Link, Navigate, useParams } from "react-router";
import { ApiError, errorText } from "../api/client";
import {
  useCanEdit,
  useCompetitorPrices,
  useSetPrice,
  useSuggestPrice,
  useWinePricing,
  useWines,
} from "../api/hooks";
import type { ServingUnit, Wine, WinePricingDetails } from "../api/types";
import { linkButton, primaryButton, secondaryButton } from "../components/buttons";
import { CompetitorForm } from "../components/CompetitorForm";
import { CompetitorRow } from "../components/CompetitorRow";
import { CostForm } from "../components/CostForm";
import { FormError, LoadState, TextField } from "../components/form";
import { Segmented } from "../components/Segmented";
import { useToast } from "../components/toastContext";
import { WineName } from "../components/WineName";
import { he } from "../i18n/he";
import { formatDate, formatILS, formatQuantity, isPrice } from "../lib/format";
import { NotFoundPage } from "./PlaceholderPage";

const t = he.pricing;

export function WinePricingPage() {
  const { id = "" } = useParams();
  const canEdit = useCanEdit();
  const wines = useWines();
  const details = useWinePricing(id);
  if (!canEdit) return <Navigate to="/wines" replace />;
  const wine = wines.data?.find((w) => w.id === id);
  const missing = details.error instanceof ApiError && [404, 422].includes(details.error.status);
  if (missing || (wines.data && !wine)) return <NotFoundPage />;
  if (!wine || !details.data)
    return (
      <LoadState
        isError={wines.isError || details.isError}
        onRetry={() => {
          void wines.refetch();
          void details.refetch();
        }}
      />
    );
  return <WinePricing key={id} wine={wine} details={details.data} />;
}

const percent = (value: string) => (
  <span className="num" dir="ltr">
    {formatQuantity(value)}%
  </span>
);

function WinePricing({ wine, details }: { wine: Wine; details: WinePricingDetails }) {
  const [unit, setUnit] = useState<ServingUnit>("bottle");
  const f = details.figures[unit];
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <Link to="/pricing" className="text-sm text-brand-800 underline">
          {t.back}
        </Link>
        <h1 className="mt-1 text-2xl font-bold text-brand-900">
          <WineName wine={wine} />
        </h1>
        <Link to={`/wines/${wine.id}`} className="text-sm text-brand-800 underline">
          {t.editWine}
        </Link>
      </div>
      <Segmented
        label={t.unit}
        value={unit}
        onChange={setUnit}
        options={(["bottle", "glass"] as const).map((u) => ({ value: u, label: he.sales.units[u] }))}
      />
      <dl className="grid grid-cols-2 gap-x-4 gap-y-4 rounded-xl border border-stone-200 bg-white p-4 sm:grid-cols-3">
        <Figure label={t.price}>{f.price && <span className="num">{formatILS(f.price)}</span>}</Figure>
        <Figure label={t.cost}>{f.cost && <span className="num">{formatILS(f.cost)}</span>}</Figure>
        <Figure label={t.margin}>{f.margin_percent && percent(f.margin_percent)}</Figure>
        <Figure label={t.markup}>{f.markup && <span className="num">{t.times(formatQuantity(f.markup))}</span>}</Figure>
        <Figure label={t.market} note={f.competitor_count > 0 ? t.marketCount(f.competitor_count) : undefined}>
          {f.competitor_median && <span className="num">{formatILS(f.competitor_median)}</span>}
        </Figure>
      </dl>
      {f.flags.length > 0 && (
        <ul className="space-y-1 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-amber-900">
          {f.flags.map((flag) => (
            <li key={flag}>
              <span className="font-medium">{t.flags[flag]}.</span>{" "}
              {flag === "cost_up" && t.costRose(formatILS(f.cost_when_priced), formatILS(f.cost))}
            </li>
          ))}
        </ul>
      )}
      <Options key={unit} wine={wine} details={details} unit={unit} />
      <Costs wine={wine} costs={details.costs} />
      <Competitors wineId={wine.id} />
    </div>
  );
}

function Figure({ label, note, children }: { label: string; note?: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-sm text-stone-500">{label}</dt>
      <dd className="text-xl font-bold text-brand-900">{children || "–"}</dd>
      {note && <dd className="text-sm text-stone-500">{note}</dd>}
    </div>
  );
}

function Options({ wine, details, unit }: { wine: Wine; details: WinePricingDetails; unit: ServingUnit }) {
  const toast = useToast();
  const setPrice = useSetPrice(wine.id);
  const suggest = useSuggestPrice(wine.id);
  const [other, setOther] = useState("");
  const { options, suggestion } = details[unit];
  const { listing } = wine;
  const canCompute = options.some((o) => o.kind !== "keep") || details.figures[unit].cost !== null;

  function change(price: string) {
    if (!listing) return;
    const { section, is_active } = listing;
    const before = { section, is_active, bottle_price: listing.bottle_price, glass_price: listing.glass_price };
    const after = { ...before, [unit === "bottle" ? "bottle_price" : "glass_price"]: price };
    const fail = (e: unknown) => toast({ text: errorText(e), error: true });
    setPrice.mutateAsync(after).then(() => {
      setOther("");
      toast({
        text: t.priceSet(formatILS(price)),
        undo: () => void setPrice.mutateAsync(before).catch(fail),
      });
    }, fail);
  }

  return (
    <section>
      <h2 className="mb-1 text-lg font-bold text-brand-800">{t.options}</h2>
      {!canCompute && <p className="text-stone-600">{t.needData}</p>}
      <ul className="divide-y divide-stone-200">
        {options.map((o) => (
          <li key={o.kind} className="flex min-h-14 items-center justify-between gap-4 py-2">
            <div className="min-w-0">
              <span className="num text-lg font-bold">{formatILS(o.price)}</span>{" "}
              <span className="text-stone-700">{t.kinds[o.kind]}</span>
              {o.margin_percent && (
                <div className="text-sm text-stone-500">
                  {t.margin} {percent(o.margin_percent)}
                  {o.markup && (
                    <>
                      {" · "}
                      <span className="num">{t.times(formatQuantity(o.markup))}</span>
                    </>
                  )}
                </div>
              )}
            </div>
            {o.kind !== "keep" && listing && (
              <button
                type="button"
                aria-label={t.setLabel(formatILS(o.price))}
                disabled={setPrice.isPending}
                onClick={() => change(o.price)}
                className={`${secondaryButton} shrink-0 px-4! py-2!`}
              >
                {t.set}
              </button>
            )}
          </li>
        ))}
      </ul>
      {listing ? (
        <form
          className="mt-2 flex items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (isPrice(other)) change(other.trim());
          }}
        >
          <div className="w-32">
            <TextField label={t.otherPrice} value={other} onChange={setOther} inputMode="decimal" autoComplete="off" />
          </div>
          <button type="submit" disabled={!isPrice(other) || setPrice.isPending} className={`${secondaryButton} px-4! py-2.5!`}>
            {t.set}
          </button>
        </form>
      ) : (
        <p className="mt-2 text-sm text-stone-600">{t.notListed}</p>
      )}

      <div className="mt-5 space-y-3">
        {suggestion && (
          <div className="rounded-xl border border-brand-200 bg-brand-50 p-4">
            <h3 className="font-bold text-brand-900">
              {t.advice}: <span className="num">{formatILS(suggestion.price)}</span>
            </h3>
            <p className="mt-1 whitespace-pre-line text-stone-800">{suggestion.explanation}</p>
            <p className="mt-2 text-sm text-stone-500">
              <span className="num">{formatDate(suggestion.created_at)}</span>
              {suggestion.outdated && <span className="text-amber-800"> · {t.adviceOutdated}</span>}
            </p>
          </div>
        )}
        {suggest.error && <FormError>{errorText(suggest.error)}</FormError>}
        {!details.ai_available ? (
          <p className="text-sm text-stone-500">{t.aiOff}</p>
        ) : (
          canCompute && (
            <button type="button" className={primaryButton} disabled={suggest.isPending} onClick={() => suggest.mutate(unit)}>
              {suggest.isPending ? t.asking : suggestion ? t.askAgain : t.ask}
            </button>
          )
        )}
      </div>
    </section>
  );
}

function Costs({ wine, costs }: { wine: Wine; costs: WinePricingDetails["costs"] }) {
  return (
    <section>
      <h2 className="mb-2 text-lg font-bold text-brand-800">{t.costHistory}</h2>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="text-sm text-stone-700">{t.newCost}</span>
        <CostForm wine={wine} />
      </div>
      {costs.length === 0 ? (
        <p className="mt-2 text-stone-500">{t.noCosts}</p>
      ) : (
        <ul className="mt-2 divide-y divide-stone-200">
          {costs.map((c) => (
            <li key={c.id} className="flex justify-between gap-4 py-2 text-sm">
              <span>
                <span className="num text-stone-500">{formatDate(c.cost_date)}</span>{" "}
                <bdi>{c.supplier ?? t.byHand}</bdi>
              </span>
              <span className="num">{formatILS(c.unit_cost)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Competitors({ wineId }: { wineId: string }) {
  const { data, isError, refetch } = useCompetitorPrices();
  const [adding, setAdding] = useState(false);
  const prices = data?.filter((p) => p.wine_id === wineId);
  return (
    <section>
      <h2 className="mb-1 text-lg font-bold text-brand-800">{he.competitors.title}</h2>
      {!prices && <LoadState isError={isError} onRetry={() => refetch()} />}
      {prices?.length === 0 && <p className="text-stone-500">{he.competitors.noneForWine}</p>}
      <ul className="divide-y divide-stone-200">
        {prices?.map((p) => (
          <li key={p.id}>
            <CompetitorRow price={p} />
          </li>
        ))}
      </ul>
      {adding ? (
        <CompetitorForm wineId={wineId} onDone={() => setAdding(false)} />
      ) : (
        <button type="button" className={linkButton} onClick={() => setAdding(true)}>
          {he.competitors.add}
        </button>
      )}
    </section>
  );
}
