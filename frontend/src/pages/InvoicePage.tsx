import { useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router";
import { ApiError, errorText } from "../api/client";
import {
  invoicePageUrl,
  useCanEdit,
  useDeleteInvoice,
  useInvoice,
  useReadInvoice,
  useReadState,
  useSaveWine,
  useSetSoldOut,
  useWines,
} from "../api/hooks";
import type { FollowUp, Invoice, Wine } from "../api/types";
import { FormError, LoadState, TextField } from "../components/form";
import { useToast } from "../components/toastContext";
import { WineName } from "../components/WineName";
import { he } from "../i18n/he";
import { formatDate, formatILS } from "../lib/format";
import { defaultSection, wineLabel } from "../lib/wines";
import { InvoiceReview } from "./InvoiceReview";
import { NotFoundPage } from "./PlaceholderPage";

const t = he.invoices;
const primary =
  "rounded-lg bg-brand-800 px-6 py-3 font-medium text-white hover:bg-brand-700 disabled:opacity-60";
const secondary =
  "rounded-lg border border-stone-300 bg-white px-6 py-3 text-stone-700 hover:bg-stone-100 disabled:opacity-60";

export function InvoicePage() {
  const { id = "" } = useParams();
  const canEdit = useCanEdit();
  if (!canEdit) return <Navigate to="/wines" replace />;
  return <InvoiceScreen key={id} id={id} />;
}

function InvoiceScreen({ id }: { id: string }) {
  const { data: invoice, error, isError, refetch } = useInvoice(id);
  const wines = useWines();
  const readState = useReadState(id);
  const [byHand, setByHand] = useState(false);

  if (!invoice || !wines.data) {
    if (error instanceof ApiError && error.status === 404) return <NotFoundPage />;
    return (
      <LoadState
        isError={isError || wines.isError}
        onRetry={() => void Promise.all([refetch(), wines.refetch()])}
      />
    );
  }

  const unread = invoice.status === "uploaded" || invoice.status === "failed";
  let content: ReactNode;
  if (invoice.status === "confirmed") content = <Confirmed invoice={invoice} wines={wines.data} />;
  else if (readState.pending || invoice.reading) content = <Reading />;
  else if (unread && !byHand)
    content = (
      <Unread invoice={invoice} error={readState.error} onByHand={() => setByHand(true)} />
    );
  else content = <InvoiceReview invoice={invoice} wines={wines.data} />;

  return (
    <div className="mx-auto max-w-7xl">
      <Link to="/invoices" className="text-sm text-brand-800 underline">
        {t.back}
      </Link>
      <h1 className="mt-1 mb-4 text-2xl font-bold text-brand-900">
        <bdi>{invoice.supplier ?? invoice.filename ?? t.unknownSupplier}</bdi>
      </h1>
      {invoice.email_from && (
        <p className="-mt-3 mb-4 text-sm break-words text-stone-500">
          {t.mailbox.from} <bdi>{invoice.email_from}</bdi>
        </p>
      )}
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Pages invoice={invoice} />
        <div className="min-w-0">
          {content}
          {invoice.status !== "confirmed" && !readState.pending && !invoice.reading && (
            <RemoveInvoice id={id} />
          )}
        </div>
      </div>
    </div>
  );
}

/** The original document. Stays in view beside the form; on a phone it is a scrollable strip. */
function Pages({ invoice }: { invoice: Invoice }) {
  const [zoomed, setZoomed] = useState(false);
  return (
    <section className="lg:sticky lg:top-4">
      <div className="max-h-[45vh] overflow-auto rounded-xl border border-stone-300 bg-stone-200 lg:max-h-[calc(100dvh-7rem)]">
        {Array.from({ length: invoice.page_count }, (_, n) => (
          <img
            key={n}
            src={invoicePageUrl(invoice.id, n + 1)}
            alt={t.page(n + 1)}
            className={`mb-2 block ${zoomed ? "w-[220%] max-w-none" : "w-full"}`}
          />
        ))}
      </div>
      <button
        type="button"
        onClick={() => setZoomed(!zoomed)}
        className="mt-1 min-h-10 text-sm text-brand-800 underline"
      >
        {zoomed ? t.zoomOut : t.zoomIn}
      </button>
    </section>
  );
}

function Reading() {
  return (
    <div role="status" className="rounded-xl border border-stone-200 bg-white p-6">
      <p className="animate-pulse text-lg font-bold text-brand-800">{t.reading}</p>
      <p className="mt-1 text-stone-500">{t.readingHint}</p>
    </div>
  );
}

function Unread({
  invoice,
  error,
  onByHand,
}: {
  invoice: Invoice;
  error: unknown;
  onByHand: () => void;
}) {
  const read = useReadInvoice();
  const reason = error ? errorText(error) : invoice.error && he.errors[invoice.error];
  return (
    <div className="space-y-4 rounded-xl border border-stone-200 bg-white p-6">
      <p className="text-lg font-bold text-brand-800">
        {invoice.status === "failed" ? t.readFailed : t.notRead}
      </p>
      {reason && <FormError>{reason}</FormError>}
      <div className="flex flex-wrap gap-3">
        <button type="button" className={primary} onClick={() => read.mutate(invoice.id)}>
          {reason ? t.readAgain : t.read}
        </button>
        <button type="button" className={secondary} onClick={onByHand}>
          {t.byHand}
        </button>
      </div>
    </div>
  );
}

function RemoveInvoice({ id }: { id: string }) {
  const navigate = useNavigate();
  const toast = useToast();
  const remove = useDeleteInvoice();
  const [asked, setAsked] = useState(false);

  function onClick() {
    if (!asked) return setAsked(true);
    remove.mutate(id, {
      onSuccess: () => {
        toast({ text: t.removed });
        navigate("/invoices");
      },
      onError: (e) => toast({ text: errorText(e), error: true }),
    });
  }

  return (
    <div className="mt-8 border-t border-stone-200 pt-4">
      <button
        type="button"
        onClick={onClick}
        onBlur={() => setAsked(false)}
        disabled={remove.isPending}
        className="min-h-10 font-medium text-red-700 underline disabled:opacity-60"
      >
        {asked ? t.confirmRemove : t.remove}
      </button>
    </div>
  );
}

function Confirmed({ invoice, wines }: { invoice: Invoice; wines: Wine[] }) {
  const byId = new Map(wines.map((w) => [w.id, w]));
  const received = invoice.lines.filter((l) => l.action !== "skip");
  const known = invoice.follow_ups.filter((f) => byId.has(f.wine_id));
  const back = known.filter((f) => f.listing_id);
  const toAdd = known.filter((f) => !f.listing_id);
  return (
    <div className="space-y-6">
      <p className="rounded-xl bg-emerald-50 px-4 py-3 font-medium text-emerald-900">
        {t.confirmed}
        {invoice.invoice_date && (
          <>
            {" · "}
            <span className="num">{formatDate(invoice.invoice_date)}</span>
          </>
        )}
        {invoice.invoice_number && (
          <>
            {" · "}
            <bdi>{t.number(invoice.invoice_number)}</bdi>
          </>
        )}
      </p>

      {known.length > 0 && (
        <section className="space-y-4 rounded-xl border border-stone-200 bg-white p-4">
          <h2 className="text-lg font-bold text-brand-800">{t.next}</h2>
          {back.length > 0 && (
            <div>
              <h3 className="font-medium">{t.backInStock}</h3>
              <ul className="divide-y divide-stone-200">
                {back.map((f) => (
                  <BackInStock key={f.wine_id} followUp={f} wine={byId.get(f.wine_id)!} />
                ))}
              </ul>
            </div>
          )}
          {toAdd.length > 0 && (
            <div>
              <h3 className="font-medium">{t.addToMenu}</h3>
              <p className="text-sm text-stone-500">{t.suggested}</p>
              <ul className="divide-y divide-stone-200">
                {toAdd.map((f) => (
                  <AddToMenu key={f.wine_id} followUp={f} wine={byId.get(f.wine_id)!} wines={wines} />
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      <ul className="divide-y divide-stone-200 rounded-xl border border-stone-200 bg-white">
        {received.map((l) => {
          const wine = l.matched_wine_id ? byId.get(l.matched_wine_id) : undefined;
          return (
            <li key={l.id} className="flex justify-between gap-4 px-4 py-3">
              <span className="min-w-0">{wine ? <WineName wine={wine} /> : <bdi>{l.raw_text}</bdi>}</span>
              <span className="shrink-0 text-stone-600">
                <span className="num">{l.quantity}</span> × <span className="num">{formatILS(l.net_unit_cost)}</span>
              </span>
            </li>
          );
        })}
        <li className="flex justify-between gap-4 px-4 py-3 font-medium">
          <span>{t.netTotal}</span>
          <span className="num">{formatILS(invoice.summary.net_total)}</span>
        </li>
      </ul>
    </div>
  );
}

function useRefreshInvoices() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: ["invoices"] });
}

function BackInStock({ followUp, wine }: { followUp: FollowUp; wine: Wine }) {
  const toast = useToast();
  const refresh = useRefreshInvoices();
  const setSoldOut = useSetSoldOut();
  const onClick = () =>
    setSoldOut
      .mutateAsync({ listingIds: [followUp.listing_id!], soldOut: false })
      .then(() => {
        toast({ text: he.soldOut.returned(wineLabel(wine)) });
        return refresh();
      })
      .catch((e: unknown) => toast({ text: errorText(e), error: true }));
  return (
    <li className="flex items-center justify-between gap-4 py-2">
      <span className="min-w-0">
        <WineName wine={wine} />
      </span>
      <button
        type="button"
        onClick={onClick}
        disabled={setSoldOut.isPending}
        className="min-h-10 shrink-0 font-medium text-brand-800 underline disabled:opacity-60"
      >
        {t.markAvailable}
      </button>
    </li>
  );
}

function AddToMenu({ followUp, wine, wines }: { followUp: FollowUp; wine: Wine; wines: Wine[] }) {
  const toast = useToast();
  const refresh = useRefreshInvoices();
  const save = useSaveWine(wine.id);
  const [price, setPrice] = useState(followUp.suggested_price?.replace(/\.00$/, "") ?? "");
  const [error, setError] = useState<string>();

  function onAdd() {
    const value = price.trim();
    if (!/^\d{1,7}(\.\d{1,2})?$/.test(value) || Number(value) <= 0)
      return setError(he.wines.invalidPrice);
    setError(undefined);
    const { listing } = wine;
    save
      .mutateAsync({
        producer: wine.producer,
        name: wine.name,
        vintage: wine.vintage,
        color: wine.color,
        bottle_size_ml: wine.bottle_size_ml,
        country: wine.country ?? "",
        region: wine.region ?? "",
        grapes: wine.grapes ?? "",
        notes: wine.notes ?? "",
        listing: {
          section: listing?.section ?? defaultSection(wines, wine.color),
          bottle_price: value,
          glass_price: listing?.glass_price ?? null,
          is_active: true,
        },
      })
      .then(() => {
        toast({ text: t.added(wineLabel(wine)) });
        return refresh();
      })
      .catch((e: unknown) => setError(errorText(e)));
  }

  return (
    <li className="py-3">
      <div className="mb-2">
        <WineName wine={wine} />
      </div>
      <div className="flex items-end gap-3">
        <div className="w-40">
          <TextField label={t.menuPrice} value={price} onChange={setPrice} inputMode="decimal" />
        </div>
        <button type="button" onClick={onAdd} disabled={save.isPending} className={secondary}>
          {t.add}
        </button>
      </div>
      {error && (
        <p role="alert" className="mt-1 text-sm text-red-700">
          {error}
        </p>
      )}
    </li>
  );
}
