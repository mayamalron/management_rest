import { type FormEvent, useState } from "react";
import { Link, Navigate } from "react-router";
import { errorText } from "../api/client";
import { useCanEdit, useSetOnMenu, useWines } from "../api/hooks";
import type { Wine } from "../api/types";
import { FormActions, FormError, LoadState, SelectField, TextField } from "../components/form";
import { Segmented } from "../components/Segmented";
import { useToast } from "../components/toastContext";
import { WineGroups } from "../components/WineGroups";
import { WineName } from "../components/WineName";
import { he } from "../i18n/he";
import { formatILS } from "../lib/format";
import { defaultSection, matchesWine, menuSections, wineLabel } from "../lib/wines";

const t = he.menu;
type Filter = "all" | "on" | "off";

const isOnMenu = (w: Wine) => w.listing?.is_active ?? false;

/** Choose which of the restaurant's wines are on the menu. */
export function MenuWinesPage() {
  const { data, isError, refetch } = useWines();
  const canEdit = useCanEdit();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  if (!canEdit) return <Navigate to="/menu" replace />;

  const wines = data ?? [];
  const on = wines.filter(isOnMenu).length;
  const counts = { all: wines.length, on, off: wines.length - on };
  const inFilter = wines.filter((w) => filter === "all" || isOnMenu(w) === (filter === "on"));
  const found = inFilter.filter((w) => matchesWine(w, query));

  return (
    <div className="mx-auto max-w-2xl">
      <Link to="/menu" className="text-sm text-brand-800 underline">
        {t.title}
      </Link>
      <h1 className="mt-1 mb-2 text-2xl font-bold text-brand-900">{t.chooseTitle}</h1>
      <p className="text-sm text-stone-500">{t.chooseHint}</p>
      <Link to="/wines/new" className="mb-4 inline-block py-2 text-sm text-brand-800 underline">
        {t.newWine}
      </Link>
      {!data ? (
        <LoadState isError={isError} onRetry={() => refetch()} />
      ) : (
        <>
          <div className="mb-6 space-y-3">
            <TextField
              label={he.wines.search}
              type="search"
              value={query}
              onChange={setQuery}
              autoComplete="off"
            />
            <Segmented
              label={t.show}
              value={filter}
              onChange={setFilter}
              options={(["all", "on", "off"] as const).map((f) => ({
                value: f,
                label: `${t.filters[f]} (${counts[f]})`,
              }))}
            />
          </div>
          {found.length === 0 && (
            <p className="text-stone-500">
              {inFilter.length > 0 || wines.length === 0
                ? he.wines.empty
                : filter === "off"
                  ? t.allOn
                  : t.noneOn}
            </p>
          )}
          <WineGroups wines={found}>{(w) => <Row wine={w} wines={wines} />}</WineGroups>
        </>
      )}
    </div>
  );
}

function Row({ wine: w, wines }: { wine: Wine; wines: Wine[] }) {
  const toast = useToast();
  const setOnMenu = useSetOnMenu(w.id);
  const [asking, setAsking] = useState(false);
  const { listing } = w;
  const onMenu = isOnMenu(w);

  // mutateAsync, not mutate callbacks: the row may leave the list before the answer arrives.
  const change = (to: boolean) =>
    setOnMenu.mutateAsync({ onMenu: to }).then(
      () =>
        toast({
          text: (to ? (listing?.sold_out ? t.addedSoldOut : t.added) : t.removed)(wineLabel(w)),
          undo: () => void change(!to),
        }),
      (e: unknown) => toast({ text: errorText(e), error: true }),
    );

  return (
    <div className="py-2">
      <div className="flex min-h-12 items-center justify-between gap-4">
        <div className={`min-w-0 ${onMenu ? "" : "text-stone-500"}`}>
          <WineName wine={w} />
          <div className="text-sm text-stone-500">
            {listing ? <span className="num">{formatILS(listing.bottle_price)}</span> : t.needsPrice}
            {listing?.sold_out && ` · ${he.wines.soldOut}`}
          </div>
        </div>
        {!asking && (
          <button
            type="button"
            aria-label={(onMenu ? t.takeOffLabel : t.putOnLabel)(wineLabel(w))}
            disabled={setOnMenu.isPending}
            onClick={() => (listing ? void change(!onMenu) : setAsking(true))}
            className={`min-h-11 w-20 shrink-0 rounded-lg border text-sm font-medium disabled:opacity-60 ${
              onMenu
                ? "border-stone-300 bg-white text-stone-700 hover:bg-stone-100"
                : "border-brand-800 bg-brand-800 text-white hover:bg-brand-700"
            }`}
          >
            {onMenu ? t.takeOff : t.putOn}
          </button>
        )}
      </div>
      {asking && <PriceForm wine={w} wines={wines} onClose={() => setAsking(false)} />}
    </div>
  );
}

const PRICE = /^\d{1,7}(\.\d{1,2})?$/;
const isPrice = (v: string) => PRICE.test(v.trim()) && Number(v) > 0;

/** A wine that was never on the menu needs a price first. */
function PriceForm({ wine, wines, onClose }: { wine: Wine; wines: Wine[]; onClose: () => void }) {
  const toast = useToast();
  const setOnMenu = useSetOnMenu(wine.id);
  const usual = defaultSection(wines, wine.color);
  const [section, setSection] = useState(usual);
  const [bottle, setBottle] = useState("");
  const [glass, setGlass] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const bottleError = isPrice(bottle) ? undefined : he.wines.invalidPrice;
  const glassError = !glass.trim() || isPrice(glass) ? undefined : he.wines.invalidPrice;

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitted(true);
    if (bottleError || glassError) return;
    setOnMenu
      .mutateAsync({
        listing: {
          section,
          bottle_price: bottle.trim(),
          glass_price: glass.trim() || null,
          is_active: true,
        },
      })
      .then(
        () => {
          toast({ text: t.added(wineLabel(wine)) });
          onClose();
        },
        () => {}, // shown in the form
      );
  }

  return (
    <form
      onSubmit={onSubmit}
      noValidate
      aria-label={t.putOnLabel(wineLabel(wine))}
      className="mt-2 space-y-4 rounded-xl border border-stone-200 bg-white p-4"
    >
      <div className="grid gap-4 sm:grid-cols-3">
        <TextField
          label={he.wines.bottlePrice}
          value={bottle}
          onChange={setBottle}
          inputMode="decimal"
          autoFocus
          error={submitted ? bottleError : undefined}
        />
        <TextField
          label={he.wines.glassPrice}
          hint={he.wines.optional}
          value={glass}
          onChange={setGlass}
          inputMode="decimal"
          error={submitted ? glassError : undefined}
        />
        <SelectField
          label={he.wines.section}
          value={section}
          onChange={setSection}
          options={[...new Set([usual, ...menuSections(wines)])].map((s) => ({ value: s, label: s }))}
        />
      </div>
      {setOnMenu.error && <FormError>{errorText(setOnMenu.error)}</FormError>}
      <FormActions saving={setOnMenu.isPending} onCancel={onClose} />
    </form>
  );
}
