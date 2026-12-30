import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { errorText } from "../api/client";
import { useConfirmInvoice, useSaveInvoice, useSuppliers } from "../api/hooks";
import { COLOR_ORDER, type Invoice, type LineAction, type Wine, type WineColor } from "../api/types";
import { FormError, SelectField, TextField } from "../components/form";
import { useToast } from "../components/toastContext";
import { WineName } from "../components/WineName";
import { he } from "../i18n/he";
import { formatILS } from "../lib/format";
import {
  formErrors,
  type FormErrors,
  hasErrors,
  type InvoiceForm,
  invoiceForm,
  invoiceInput,
  type LineForm,
  newLine,
} from "../lib/invoiceForm";
import { matchesWine } from "../lib/wines";

const t = he.invoices;
const SURE = 0.85;
const NO_ERRORS: FormErrors = { invoice: {}, lines: {} };

/** Unsaved edits, kept in the query cache so visiting another screen doesn't lose them. */
function useDraft(invoice: Invoice) {
  const qc = useQueryClient();
  const key = ["invoice-draft", invoice.id];
  const [draft, setDraft] = useState(() => qc.getQueryData<InvoiceForm>(key) ?? null);
  useEffect(() => {
    if (!draft) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [draft]);
  return [
    draft,
    (next: InvoiceForm | null) => {
      setDraft(next);
      qc.setQueryDefaults(["invoice-draft"], { gcTime: Infinity });
      if (next) qc.setQueryData(key, next);
      else qc.removeQueries({ queryKey: key });
    },
  ] as const;
}

export function InvoiceReview({ invoice, wines }: { invoice: Invoice; wines: Wine[] }) {
  const toast = useToast();
  const suppliers = useSuppliers().data ?? [];
  const save = useSaveInvoice(invoice.id);
  const confirm = useConfirmInvoice(invoice.id);
  const [draft, setDraft] = useDraft(invoice);
  /** What was asked for, so errors show only after trying. */
  const [tried, setTried] = useState<"save" | "review" | null>(null);
  const [confirming, setConfirming] = useState(false);

  const form = draft ?? invoiceForm(invoice);
  const errors = tried ? formErrors(form, tried === "review") : NO_ERRORS;
  const set = (changes: Partial<InvoiceForm>) => {
    setConfirming(false);
    setDraft({ ...form, ...changes });
  };
  const setLine = (key: string, changes: Partial<LineForm>) =>
    set({ lines: form.lines.map((l) => (l.key === key ? { ...l, ...changes } : l)) });

  function submit(mode: "save" | "review") {
    setTried(mode);
    if (hasErrors(formErrors(form, mode === "review"))) return;
    save.mutate(invoiceInput(form), {
      onSuccess: () => {
        setDraft(null);
        setTried(null);
        if (mode === "review") setConfirming(true);
        else toast({ text: t.saved });
      },
    });
  }

  return (
    <div className="space-y-6">
      {!draft && !confirming && <Warnings codes={invoice.warnings} />}

      <fieldset className="grid grid-cols-2 gap-4">
        <legend className="mb-3 text-lg font-bold text-brand-800">{t.details}</legend>
        <div className="col-span-2 grid gap-4 sm:grid-cols-2">
          <SelectField
            label={t.supplier}
            value={form.supplierId}
            onChange={(supplierId) => set({ supplierId })}
            options={[
              { value: "", label: t.newSupplier },
              ...suppliers.map((s) => ({ value: s.id, label: s.name })),
            ]}
          />
          {!form.supplierId && (
            <TextField label={t.supplierName} value={form.supplierName} onChange={(supplierName) => set({ supplierName })} error={errors.invoice.supplierName} maxLength={200} />
          )}
        </div>
        <TextField label={t.invoiceNumber} value={form.number} onChange={(number) => set({ number })} maxLength={100} />
        <TextField label={t.date} type="date" value={form.date} onChange={(date) => set({ date })} />
        <SelectField
          label={t.vat}
          value={form.vat}
          onChange={(vat) => set({ vat })}
          error={errors.invoice.vat}
          warn={form.vat === "unknown" ? t.check : undefined}
          options={(["unknown", "net", "gross"] as const).map((v) => ({ value: v, label: t.vatChoices[v] }))}
        />
        <TextField label={t.vatRate} value={form.vatRate} onChange={(vatRate) => set({ vatRate })} error={errors.invoice.vatRate} inputMode="decimal" placeholder="18" />
        <TextField label={t.subtotal} value={form.subtotal} onChange={(subtotal) => set({ subtotal })} error={errors.invoice.subtotal} inputMode="decimal" />
        <TextField label={t.vatAmount} value={form.vatAmount} onChange={(vatAmount) => set({ vatAmount })} error={errors.invoice.vatAmount} inputMode="decimal" />
        <TextField label={t.total} value={form.total} onChange={(total) => set({ total })} error={errors.invoice.total} inputMode="decimal" />
      </fieldset>

      <section>
        <h2 className="mb-3 text-lg font-bold text-brand-800">{t.lines(form.lines.length)}</h2>
        <ul className="space-y-4">
          {form.lines.map((line, i) => (
            <Line
              key={line.key}
              number={i + 1}
              line={line}
              errors={errors.lines[line.key] ?? {}}
              wines={wines}
              onChange={(changes) => setLine(line.key, changes)}
              onRemove={() => set({ lines: form.lines.filter((l) => l !== line) })}
            />
          ))}
        </ul>
        <button
          type="button"
          onClick={() => set({ lines: [...form.lines, newLine()] })}
          className="mt-3 min-h-10 font-medium text-brand-800 underline"
        >
          {t.addLine}
        </button>
      </section>

      {hasErrors(errors) && <FormError>{errors.invoice.lines ?? t.fixFirst}</FormError>}
      {save.error && <FormError>{errorText(save.error)}</FormError>}

      {confirming ? (
        <ConfirmBox
          invoice={invoice}
          pending={confirm.isPending}
          error={confirm.error}
          onConfirm={() => confirm.mutate()}
          onBack={() => {
            confirm.reset();
            setConfirming(false);
          }}
        />
      ) : (
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => submit("review")}
            disabled={save.isPending}
            className="rounded-lg bg-brand-800 px-6 py-3 font-medium text-white hover:bg-brand-700 disabled:opacity-60"
          >
            {save.isPending ? he.common.saving : t.review}
          </button>
          <button
            type="button"
            onClick={() => submit("save")}
            disabled={save.isPending}
            className="rounded-lg border border-stone-300 bg-white px-6 py-3 text-stone-700 hover:bg-stone-100 disabled:opacity-60"
          >
            {t.save}
          </button>
        </div>
      )}
    </div>
  );
}

function Warnings({ codes }: { codes: string[] }) {
  if (codes.length === 0) return null;
  return (
    <ul className="space-y-1 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
      {codes.map((c) => (
        <li key={c}>{t.warnings[c] ?? c}</li>
      ))}
    </ul>
  );
}

function ConfirmBox({
  invoice,
  pending,
  error,
  onConfirm,
  onBack,
}: {
  invoice: Invoice;
  pending: boolean;
  error: unknown;
  onConfirm: () => void;
  onBack: () => void;
}) {
  const box = useRef<HTMLElement>(null);
  useEffect(() => {
    box.current?.scrollIntoView?.({ block: "nearest" });
    box.current?.focus({ preventScroll: true });
  }, []);
  const { bottles, new_wines, net_total } = invoice.summary;
  return (
    <section
      ref={box}
      tabIndex={-1}
      aria-label={t.confirmTitle}
      className="space-y-3 rounded-xl border-2 border-brand-700 bg-white p-4 outline-none"
    >
      <h2 className="text-lg font-bold text-brand-800">{t.confirmTitle}</h2>
      <ul className="list-inside list-disc">
        <li>{t.willReceive(bottles)}</li>
        {new_wines > 0 && <li>{t.willCreate(new_wines)}</li>}
        <li>
          {t.netTotal}: <span className="num">{formatILS(net_total)}</span>
        </li>
      </ul>
      <Warnings codes={invoice.warnings} />
      {error ? <FormError>{errorText(error)}</FormError> : null}
      <p className="text-sm text-stone-500">{t.confirmHint}</p>
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={onConfirm}
          disabled={pending}
          className="rounded-lg bg-brand-800 px-6 py-3 font-medium text-white hover:bg-brand-700 disabled:opacity-60"
        >
          {pending ? t.confirming : t.confirm}
        </button>
        <button
          type="button"
          onClick={onBack}
          disabled={pending}
          className="rounded-lg border border-stone-300 bg-white px-6 py-3 text-stone-700 hover:bg-stone-100"
        >
          {t.keepEditing}
        </button>
      </div>
    </section>
  );
}

interface LineProps {
  number: number;
  line: LineForm;
  errors: Partial<Record<keyof LineForm, string>>;
  wines: Wine[];
  onChange: (changes: Partial<LineForm>) => void;
  onRemove: () => void;
}

const ACTIONS: LineAction[] = ["match", "create", "skip"];

function Line({ number, line, errors, wines, onChange, onRemove }: LineProps) {
  const [touched, setTouched] = useState<ReadonlySet<string>>(new Set());
  const set =
    <K extends keyof LineForm>(key: K, serverName: string) =>
    (value: LineForm[K]) => {
      setTouched((old) => new Set(old).add(serverName));
      onChange({ [key]: value });
    };
  const warn = (serverName: string) =>
    line.saved?.uncertain.includes(serverName) && !touched.has(serverName) ? t.check : undefined;

  const skipped = line.action === "skip";
  const numbersTouched = ["quantity", "unit_cost", "line_total"].some((f) => touched.has(f));
  const saved = skipped || numbersTouched ? null : line.saved;
  const sameWine = line.wineId != null && line.wineId === line.saved?.matched_wine_id;
  const unsure = sameWine && Number(line.saved?.match_confidence ?? 1) < SURE;

  return (
    <li
      aria-label={t.line(number)}
      className={`rounded-xl border border-stone-200 p-4 ${skipped ? "bg-stone-50" : "bg-white"}`}
    >
      {line.raw && (
        <p className={`mb-3 ${skipped ? "text-stone-500" : "font-medium text-stone-900"}`}>
          <bdi>{line.raw}</bdi>
        </p>
      )}
      <div role="radiogroup" aria-label={t.action} className="mb-4 flex gap-1 rounded-lg bg-stone-100 p-1">
        {ACTIONS.map((a) => (
          <button
            key={a}
            type="button"
            role="radio"
            aria-checked={line.action === a}
            onClick={() => onChange({ action: a })}
            className={`min-h-10 flex-1 rounded-md px-2 text-sm ${
              line.action === a ? "bg-white font-medium text-brand-800 shadow-sm" : "text-stone-600"
            }`}
          >
            {t.actions[a]}
          </button>
        ))}
      </div>

      {!skipped && (
        <div className="space-y-4">
          {line.action === "match" ? (
            <WinePicker
              wines={wines}
              value={line.wineId}
              onChange={(wineId) => onChange({ wineId })}
              warn={unsure ? t.unsureMatch : undefined}
              error={errors.wineId}
            />
          ) : (
            <NewWine line={line} errors={errors} set={set} warn={warn} />
          )}
          <div className="grid grid-cols-3 gap-3">
            <TextField label={t.quantity} value={line.quantity} onChange={set("quantity", "quantity")} error={errors.quantity} warn={warn("quantity")} inputMode="numeric" />
            <TextField label={t.unitCost} value={line.unitCost} onChange={set("unitCost", "unit_cost")} error={errors.unitCost} warn={warn("unit_cost")} inputMode="decimal" />
            <TextField label={t.lineTotal} value={line.total} onChange={set("total", "line_total")} error={errors.total} warn={warn("line_total")} inputMode="decimal" />
          </div>
          {saved && !saved.adds_up && <p className="text-sm text-amber-800">{t.doesntAddUp}</p>}
          {saved?.net_unit_cost && (
            <p className="text-sm text-stone-500">
              {t.netCost}: <span className="num">{formatILS(saved.net_unit_cost)}</span>
              {sameWine && saved.last_cost && (
                <span className={saved.last_cost === saved.net_unit_cost ? "" : "font-medium text-amber-800"}>
                  {" · "}
                  {t.lastCost}: <span className="num">{formatILS(saved.last_cost)}</span>
                </span>
              )}
            </p>
          )}
        </div>
      )}
      {!line.saved && (
        <button type="button" onClick={onRemove} className="mt-3 min-h-10 text-sm text-red-700 underline">
          {t.removeLine}
        </button>
      )}
    </li>
  );
}

function NewWine({
  line,
  errors,
  set,
  warn,
}: {
  line: LineForm;
  errors: LineProps["errors"];
  set: <K extends keyof LineForm>(key: K, serverName: string) => (value: LineForm[K]) => void;
  warn: (serverName: string) => string | undefined;
}) {
  return (
    <div className="grid grid-cols-2 gap-3">
      <TextField label={he.wines.producer} value={line.producer} onChange={set("producer", "producer")} error={errors.producer} warn={warn("producer")} maxLength={200} />
      <TextField label={he.wines.name} value={line.name} onChange={set("name", "name")} error={errors.name} warn={warn("name")} maxLength={300} />
      <SelectField<WineColor | "">
        label={he.wines.color}
        value={line.color}
        onChange={set("color", "color")}
        error={errors.color}
        warn={warn("color")}
        options={[
          { value: "", label: t.vatChoices.unknown },
          ...COLOR_ORDER.map((c) => ({ value: c, label: he.colors[c] })),
        ]}
      />
      <TextField label={he.wines.vintage} value={line.vintage} onChange={set("vintage", "vintage")} error={errors.vintage} warn={warn("vintage")} inputMode="numeric" maxLength={4} />
      <TextField label={he.wines.bottleSize} value={line.size} onChange={set("size", "bottle_size_ml")} error={errors.size} warn={warn("bottle_size_ml")} inputMode="numeric" maxLength={5} />
      <TextField label={he.wines.country} value={line.country} onChange={set("country", "country")} maxLength={100} />
      <TextField label={he.wines.region} value={line.region} onChange={set("region", "region")} maxLength={200} />
      <TextField label={he.wines.grapes} value={line.grapes} onChange={set("grapes", "grapes")} maxLength={300} />
    </div>
  );
}

const MAX_RESULTS = 8;

function WinePicker({
  wines,
  value,
  onChange,
  warn,
  error,
}: {
  wines: Wine[];
  value: string | null;
  onChange: (id: string | null) => void;
  warn?: string;
  error?: string;
}) {
  const [query, setQuery] = useState("");
  const selected = wines.find((w) => w.id === value);
  if (selected)
    return (
      <div>
        <p className="mb-1 text-sm font-medium text-stone-700">
          {t.wine}
          {warn && <span className="font-normal text-amber-800"> · {warn}</span>}
        </p>
        <div
          className={`flex items-center justify-between gap-3 rounded-lg border px-3 py-2 ${
            warn ? "border-amber-500 bg-amber-50" : "border-stone-300"
          }`}
        >
          <span className="min-w-0">
            <WineName wine={selected} />
            {selected.bottle_size_ml !== 750 && (
              <span className="num text-sm text-stone-500"> {selected.bottle_size_ml}</span>
            )}
          </span>
          <button
            type="button"
            onClick={() => onChange(null)}
            className="min-h-8 shrink-0 text-sm text-brand-800 underline"
          >
            {t.changeWine}
          </button>
        </div>
      </div>
    );
  const found = query.trim() ? wines.filter((w) => matchesWine(w, query)).slice(0, MAX_RESULTS) : [];
  return (
    <div>
      <TextField label={t.wine} type="search" placeholder={t.findWine} value={query} onChange={setQuery} error={error} autoComplete="off" />
      {query.trim() && (
        <ul className="mt-1 divide-y divide-stone-100 rounded-lg border border-stone-200 bg-white">
          {found.map((w) => (
            <li key={w.id}>
              <button
                type="button"
                onClick={() => {
                  setQuery("");
                  onChange(w.id);
                }}
                className="min-h-11 w-full px-3 py-2 text-start hover:bg-stone-50"
              >
                <WineName wine={w} />{" "}
                <span className="text-sm text-stone-500">{he.colors[w.color]}</span>
              </button>
            </li>
          ))}
          {found.length === 0 && <li className="px-3 py-2 text-stone-500">{he.wines.empty}</li>}
        </ul>
      )}
    </div>
  );
}
