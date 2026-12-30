import { type FormEvent, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router";
import { errorText } from "../api/client";
import {
  useArchiveWine,
  useCanEdit,
  usePriceHistory,
  useSaveWine,
  useWines,
} from "../api/hooks";
import { COLOR_ORDER, type Wine } from "../api/types";
import { FormActions, FormError, LoadState, SelectField, TextArea, TextField } from "../components/form";
import { useToast } from "../components/toastContext";
import { he } from "../i18n/he";
import { formatDate, formatILS, israelDay } from "../lib/format";
import { defaultSection, menuSections } from "../lib/wines";
import { NotFoundPage } from "./PlaceholderPage";

const PRICE = /^\d{1,7}(\.\d{1,2})?$/;
const isPrice = (v: string) => PRICE.test(v) && Number(v) > 0;
/** "210.00" -> "210" for editing; the value stays a string throughout. */
const editable = (price: string | null | undefined) => price?.replace(/\.00$/, "") ?? "";

export function WineFormPage() {
  const { id } = useParams();
  const canEdit = useCanEdit();
  const { data, isError, refetch } = useWines();
  if (!canEdit) return <Navigate to="/wines" replace />;
  if (!data) return <LoadState isError={isError} onRetry={() => refetch()} />;
  const wine = id ? data.find((w) => w.id === id) : undefined;
  if (id && !wine) return <NotFoundPage />;
  return <WineForm key={id ?? "new"} wine={wine} wines={data} />;
}

function WineForm({ wine, wines }: { wine?: Wine; wines: Wine[] }) {
  const navigate = useNavigate();
  const toast = useToast();
  const save = useSaveWine(wine?.id);
  const archive = useArchiveWine();
  const listing = wine?.listing;

  const [form, setForm] = useState({
    producer: wine?.producer ?? "",
    name: wine?.name ?? "",
    vintage: wine?.vintage?.toString() ?? "",
    color: wine?.color ?? COLOR_ORDER[1]!,
    country: wine?.country ?? "",
    region: wine?.region ?? "",
    grapes: wine?.grapes ?? "",
    size: String(wine?.bottle_size_ml ?? 750),
    notes: wine?.notes ?? "",
    onMenu: wine ? (listing?.is_active ?? false) : true,
    // null = follow the wine's color until the user types a section.
    section: (listing?.section ?? null) as string | null,
    bottle: editable(listing?.bottle_price),
    glass: editable(listing?.glass_price),
  });
  const [submitted, setSubmitted] = useState(false);
  const set =
    <K extends keyof typeof form>(key: K) =>
    (value: (typeof form)[K]) =>
      setForm((f) => ({ ...f, [key]: value }));

  const section = form.section ?? defaultSection(wines, form.color);
  const v = {
    vintage: form.vintage.trim(),
    size: form.size.trim(),
    bottle: form.bottle.trim(),
    glass: form.glass.trim(),
  };
  const thisYear = Number(israelDay().slice(0, 4));
  const errors: Partial<Record<keyof typeof form, string>> = {};
  if (!form.producer.trim()) errors.producer = he.common.required;
  if (!form.name.trim()) errors.name = he.common.required;
  if (v.vintage && !(/^\d{4}$/.test(v.vintage) && +v.vintage >= 1800 && +v.vintage <= thisYear))
    errors.vintage = he.wines.invalidVintage;
  if (!(/^\d+$/.test(v.size) && +v.size >= 50 && +v.size <= 30000))
    errors.size = he.wines.invalidSize;
  if (form.onMenu) {
    if (!section.trim()) errors.section = he.common.required;
    if (!isPrice(v.bottle)) errors.bottle = he.wines.invalidPrice;
    if (v.glass && !isPrice(v.glass)) errors.glass = he.wines.invalidPrice;
  }
  const shown = submitted ? errors : {};

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitted(true);
    if (Object.keys(errors).length > 0) return;
    save.mutate(
      {
        producer: form.producer,
        name: form.name,
        vintage: v.vintage ? Number(v.vintage) : null,
        color: form.color,
        country: form.country,
        region: form.region,
        grapes: form.grapes,
        bottle_size_ml: Number(v.size),
        notes: form.notes,
        listing: form.onMenu
          ? { section, bottle_price: v.bottle, glass_price: v.glass || null, is_active: true }
          : listing
            ? {
                section: listing.section,
                bottle_price: listing.bottle_price,
                glass_price: listing.glass_price,
                is_active: false,
              }
            : null,
      },
      {
        onSuccess: () => {
          toast({ text: he.wines.saved });
          navigate("/wines");
        },
      },
    );
  }

  function onArchive() {
    if (!wine) return;
    const { id } = wine;
    const fail = (e: unknown) => toast({ text: errorText(e), error: true });
    archive.mutateAsync({ id, archive: true }).then(() => {
      navigate("/wines");
      toast({
        text: he.wines.archived,
        undo: () => void archive.mutateAsync({ id, archive: false }).catch(fail),
      });
    }, fail);
  }

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="mb-4 text-2xl font-bold text-brand-900">
        {wine ? he.wines.edit : he.wines.add}
      </h1>
      <form onSubmit={onSubmit} noValidate className="space-y-6">
        <fieldset className="grid gap-4 sm:grid-cols-2">
          <legend className="mb-3 text-lg font-bold text-brand-800">{he.wines.details}</legend>
          <TextField label={he.wines.producer} value={form.producer} onChange={set("producer")} error={shown.producer} maxLength={200} />
          <TextField label={he.wines.name} value={form.name} onChange={set("name")} error={shown.name} maxLength={300} />
          <SelectField
            label={he.wines.color}
            value={form.color}
            onChange={set("color")}
            options={COLOR_ORDER.map((c) => ({ value: c, label: he.colors[c] }))}
          />
          <TextField label={he.wines.vintage} hint={he.wines.vintageHint} value={form.vintage} onChange={set("vintage")} error={shown.vintage} inputMode="numeric" maxLength={4} />
          <TextField label={he.wines.country} value={form.country} onChange={set("country")} maxLength={100} />
          <TextField label={he.wines.region} value={form.region} onChange={set("region")} maxLength={200} />
          <TextField label={he.wines.grapes} value={form.grapes} onChange={set("grapes")} maxLength={300} />
          <TextField label={he.wines.bottleSize} value={form.size} onChange={set("size")} error={shown.size} inputMode="numeric" maxLength={5} />
          <div className="sm:col-span-2">
            <TextArea label={he.wines.notes} value={form.notes} onChange={set("notes")} maxLength={5000} />
          </div>
        </fieldset>

        <fieldset className="rounded-xl border border-stone-200 bg-white p-4">
          <label className="flex min-h-8 items-center gap-3 font-medium">
            <input
              type="checkbox"
              checked={form.onMenu}
              onChange={(e) => set("onMenu")(e.target.checked)}
              className="size-5 accent-brand-800"
            />
            {he.wines.onMenu}
          </label>
          {form.onMenu && (
            <div className="mt-4 grid gap-4 sm:grid-cols-3">
              <TextField label={he.wines.section} value={section} onChange={set("section")} error={shown.section} list="menu-sections" maxLength={100} />
              <TextField label={he.wines.bottlePrice} value={form.bottle} onChange={set("bottle")} error={shown.bottle} inputMode="decimal" />
              <TextField label={he.wines.glassPrice} hint={he.wines.optional} value={form.glass} onChange={set("glass")} error={shown.glass} inputMode="decimal" />
              <datalist id="menu-sections">
                {menuSections(wines).map((s) => (
                  <option key={s} value={s} />
                ))}
              </datalist>
            </div>
          )}
        </fieldset>

        {save.error && <FormError>{errorText(save.error)}</FormError>}
        <FormActions saving={save.isPending} onCancel={() => navigate("/wines")} />
      </form>

      {listing && <PriceHistory wineId={wine.id} />}

      {wine && (
        <div className="mt-8 border-t border-stone-200 pt-4">
          <button
            type="button"
            onClick={onArchive}
            disabled={archive.isPending}
            className="min-h-10 font-medium text-red-700 underline disabled:opacity-60"
          >
            {he.wines.archive}
          </button>
          <p className="text-sm text-stone-500">{he.wines.archiveHint}</p>
        </div>
      )}
    </div>
  );
}

function PriceHistory({ wineId }: { wineId: string }) {
  const { data } = usePriceHistory(wineId);
  if (!data?.length) return null;
  return (
    <section className="mt-8">
      <h2 className="mb-2 text-lg font-bold text-brand-800">{he.wines.priceHistory}</h2>
      <ul className="divide-y divide-stone-200 text-sm">
        {data.map((p) => (
          <li key={p.id} className="flex justify-between gap-4 py-2">
            <span className="num text-stone-500">{formatDate(p.changed_at)}</span>
            <span>
              {he.wines.bottle} <span className="num">{formatILS(p.bottle_price)}</span>
              {p.glass_price && (
                <>
                  {" · "}
                  {he.wines.glass} <span className="num">{formatILS(p.glass_price)}</span>
                </>
              )}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
