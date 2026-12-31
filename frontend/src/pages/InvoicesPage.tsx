import { type ChangeEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { errorText } from "../api/client";
import { useCanEdit, useInvoices, useReadInvoice, useUploadInvoice } from "../api/hooks";
import type { InvoiceListItem } from "../api/types";
import { FormError, LoadState } from "../components/form";
import { InvoiceMailbox } from "../components/InvoiceMailbox";
import { he } from "../i18n/he";
import { formatDate, formatILS } from "../lib/format";

const t = he.invoices;

export function InvoicesPage() {
  const canEdit = useCanEdit();
  if (!canEdit) return <Navigate to="/wines" replace />;
  return <Invoices />;
}

function Invoices() {
  const navigate = useNavigate();
  const { data, isError, refetch } = useInvoices();
  const upload = useUploadInvoice();
  const read = useReadInvoice();

  function onFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // so the same file can be chosen again
    if (!file) return;
    upload.mutate(file, {
      onSuccess: ({ id }) => {
        read.mutate(id);
        navigate(`/invoices/${id}`);
      },
    });
  }

  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-2 flex items-center justify-between gap-4">
        <h1 className="text-2xl font-bold text-brand-900">{t.title}</h1>
        <label
          className={`cursor-pointer rounded-lg bg-brand-800 px-5 py-3 font-medium text-white focus-within:ring-2 focus-within:ring-brand-600 focus-within:ring-offset-2 hover:bg-brand-700 ${
            upload.isPending ? "pointer-events-none opacity-60" : ""
          }`}
        >
          {upload.isPending ? t.uploading : t.upload}
          <input
            type="file"
            accept=".pdf,.jpg,.jpeg,.png,.heic,.heif,application/pdf,image/*"
            disabled={upload.isPending}
            onChange={onFile}
            className="sr-only"
          />
        </label>
      </div>
      <p className="mb-4 text-sm text-stone-500">{t.uploadHint}</p>
      {upload.error && (
        <div className="mb-4">
          <FormError>{errorText(upload.error)}</FormError>
        </div>
      )}
      <InvoiceMailbox />
      {!data ? (
        <LoadState isError={isError} onRetry={() => refetch()} />
      ) : data.length === 0 ? (
        <p className="text-stone-500">{t.empty}</p>
      ) : (
        <ul className="divide-y divide-stone-200 rounded-xl border border-stone-200 bg-white">
          {data.map((i) => (
            <InvoiceRow key={i.id} invoice={i} />
          ))}
        </ul>
      )}
    </div>
  );
}

const STATUS_CLASS = {
  uploaded: "bg-stone-100 text-stone-700",
  extracted: "bg-amber-100 text-amber-900",
  reviewed: "bg-brand-50 text-brand-800",
  confirmed: "bg-emerald-50 text-emerald-800",
  failed: "bg-red-50 text-red-700",
};

function InvoiceRow({ invoice: i }: { invoice: InvoiceListItem }) {
  return (
    <li>
      <Link
        to={`/invoices/${i.id}`}
        className="flex items-center justify-between gap-4 px-4 py-3 hover:bg-stone-50"
      >
        <div className="min-w-0">
          <div className="truncate font-medium text-stone-900">
            <bdi>{i.supplier ?? i.filename ?? t.unknownSupplier}</bdi>
          </div>
          {i.email_from && (
            <div className="truncate text-sm text-stone-500">
              {t.mailbox.from} <bdi>{i.email_from}</bdi>
            </div>
          )}
          <div className="text-sm text-stone-500">
            {i.invoice_number && (
              <>
                <bdi>{t.number(i.invoice_number)}</bdi> ·{" "}
              </>
            )}
            {!i.invoice_date && (i.email_from ? t.mailbox.arrivedOn : t.uploadedOn)}
            <span className="num">{formatDate(i.invoice_date ?? i.created_at)}</span>
          </div>
        </div>
        <div className="shrink-0 text-end">
          <div className="num font-medium">{formatILS(i.total_amount)}</div>
          <span className={`rounded-full px-2.5 py-0.5 text-xs ${STATUS_CLASS[i.status]}`}>
            {i.reading ? t.reading : t.statuses[i.status]}
          </span>
        </div>
      </Link>
    </li>
  );
}
