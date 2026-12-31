import { useState } from "react";
import { Link, Navigate } from "react-router";
import { errorText } from "../api/client";
import { useCanEdit, useCompetitorPrices, useSaveCompetitorPrice, useWines } from "../api/hooks";
import type { CompetitorPrice, Wine } from "../api/types";
import { linkButton, primaryButton, secondaryButton } from "../components/buttons";
import { CompetitorForm } from "../components/CompetitorForm";
import { CompetitorRow } from "../components/CompetitorRow";
import { LoadState, TextField } from "../components/form";
import { useToast } from "../components/toastContext";
import { WineName } from "../components/WineName";
import { WinePicker } from "../components/WinePicker";
import { he } from "../i18n/he";
import { matchesWine } from "../lib/wines";

const t = he.competitors;

export function CompetitorsPage() {
  const canEdit = useCanEdit();
  const wines = useWines();
  const prices = useCompetitorPrices();
  const [adding, setAdding] = useState(false);
  const [query, setQuery] = useState("");
  if (!canEdit) return <Navigate to="/wines" replace />;
  if (!wines.data || !prices.data)
    return (
      <LoadState
        isError={wines.isError || prices.isError}
        onRetry={() => {
          void wines.refetch();
          void prices.refetch();
        }}
      />
    );

  const byId = new Map(wines.data.map((w) => [w.id, w]));
  const q = query.trim().toLowerCase();
  const matches = (p: CompetitorPrice) => {
    const wine = p.wine_id ? byId.get(p.wine_id) : undefined;
    return (
      `${p.competitor_name} ${p.wine_text ?? ""}`.toLowerCase().includes(q) ||
      (wine !== undefined && matchesWine(wine, query))
    );
  };
  const found = prices.data.filter(matches);
  const unlinked = found.filter((p) => !p.wine_id);
  const linked = found.filter((p) => p.wine_id);

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <div>
        <Link to="/pricing" className="text-sm text-brand-800 underline">
          {he.pricing.back}
        </Link>
        <h1 className="mt-1 text-2xl font-bold text-brand-900">{t.title}</h1>
        <p className="text-sm text-stone-500">{t.hint}</p>
      </div>
      {adding ? (
        <CompetitorForm wines={wines.data} onDone={() => setAdding(false)} />
      ) : (
        <div className="flex flex-wrap gap-3">
          <button type="button" className={primaryButton} onClick={() => setAdding(true)}>
            {t.add}
          </button>
          <Link to="/pricing/competitors/import" className={secondaryButton}>
            {t.import}
          </Link>
        </div>
      )}
      {prices.data.length === 0 ? (
        <p className="text-stone-500">{t.none}</p>
      ) : (
        <TextField label={t.search} type="search" value={query} onChange={setQuery} autoComplete="off" />
      )}
      {unlinked.length > 0 && (
        <section className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3">
          <h2 className="font-bold text-amber-900">{t.unlinked(unlinked.length)}</h2>
          <p className="text-sm text-amber-900">{t.unlinkedHint}</p>
          <ul className="divide-y divide-amber-200">
            {unlinked.map((p) => (
              <li key={p.id}>
                <Unlinked price={p} wines={wines.data} />
              </li>
            ))}
          </ul>
        </section>
      )}
      {linked.length > 0 && (
        <section>
          <h2 className="text-lg font-bold text-brand-800">{t.all}</h2>
          <ul className="divide-y divide-stone-200">
            {linked.map((p) => {
              const wine = byId.get(p.wine_id!);
              return (
                <li key={p.id}>
                  <CompetitorRow price={p}>
                    {wine ? (
                      <Link to={`/pricing/${wine.id}`} className="text-brand-800 underline">
                        <WineName wine={wine} />
                      </Link>
                    ) : (
                      <bdi>{p.wine_text}</bdi>
                    )}
                  </CompetitorRow>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}

function Unlinked({ price, wines }: { price: CompetitorPrice; wines: Wine[] }) {
  const toast = useToast();
  const save = useSaveCompetitorPrice();
  const [open, setOpen] = useState(false);
  const link = (wineId: string | null) => {
    if (!wineId) return;
    save.mutateAsync({ ...price, wine_id: wineId }).then(
      () => toast({ text: t.linked }),
      (e: unknown) => toast({ text: errorText(e), error: true }),
    );
  };
  return (
    <>
      <CompetitorRow price={price}>
        <bdi>{price.wine_text}</bdi>
      </CompetitorRow>
      {open ? (
        <div className="pb-3">
          <WinePicker label={t.wine} wines={wines} value={null} onChange={link} />
        </div>
      ) : (
        <button type="button" className={`${linkButton} text-sm`} onClick={() => setOpen(true)}>
          {t.link}
        </button>
      )}
    </>
  );
}
