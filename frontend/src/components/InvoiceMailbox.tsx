import { errorText } from "../api/client";
import { useInvoiceMailbox, useMailHandled } from "../api/hooks";
import type { InvoiceMail } from "../api/types";
import { he } from "../i18n/he";
import { formatDate, formatDateTime } from "../lib/format";
import { FormError } from "./form";

const t = he.invoices.mailbox;

/** Where to send invoices, whether the mailbox works, and emails a person has to look at. */
export function InvoiceMailbox() {
  const { data } = useInvoiceMailbox();
  if (!data) return null;
  return (
    <>
      {data.address && (
        <p className="mb-4 text-sm text-stone-500">
          {t.sendTo} <bdi className="font-medium text-stone-700">{data.address}</bdi>
          {data.checked_at ? (
            <>
              {" · "}
              {t.checked} <span className="num">{formatDateTime(data.checked_at)}</span>
            </>
          ) : (
            !data.error && ` · ${t.notYet}`
          )}
        </p>
      )}
      {data.error && (
        <div className="mb-4">
          <FormError>{t.errors[data.error] ?? t.errors.mailbox_unreachable}</FormError>
        </div>
      )}
      {data.attention.length > 0 && (
        <section className="mb-6 rounded-xl border border-amber-300 bg-amber-50 p-4">
          <h2 className="font-bold text-amber-900">{t.attention(data.attention.length)}</h2>
          <p className="text-sm text-amber-900">{t.attentionHint}</p>
          <ul className="mt-2 divide-y divide-amber-200">
            {data.attention.map((m) => (
              <MailRow key={m.id} mail={m} />
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

function MailRow({ mail: m }: { mail: InvoiceMail }) {
  const handled = useMailHandled();
  return (
    <li className="flex items-center justify-between gap-4 py-3">
      <div className="min-w-0">
        <div className="font-medium break-words text-stone-900">
          <bdi>{m.subject || t.noSubject}</bdi>
        </div>
        <div className="text-sm break-words text-stone-600">
          <bdi>{m.sender}</bdi> · <span className="num">{formatDate(m.sent_at)}</span>
        </div>
        {m.problems.map((p, n) => (
          <div key={n} className="text-sm break-words text-amber-900">
            {p.filename && (
              <>
                <bdi>{p.filename}</bdi>:{" "}
              </>
            )}
            {t.problems[p.code] ?? he.errors[p.code] ?? he.errors.generic}
          </div>
        ))}
        {m.invoice_count > 0 && (
          <div className="text-sm text-stone-600">{t.alsoCameIn(m.invoice_count)}</div>
        )}
        {handled.error && <FormError>{errorText(handled.error)}</FormError>}
      </div>
      <button
        type="button"
        disabled={handled.isPending}
        onClick={() => handled.mutate(m.id)}
        className="min-h-11 shrink-0 rounded-lg border border-stone-300 bg-white px-4 text-stone-700 hover:bg-stone-100 disabled:opacity-60"
      >
        {t.handled}
      </button>
    </li>
  );
}
