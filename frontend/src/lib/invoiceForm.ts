import type {
  Invoice,
  InvoiceInput,
  InvoiceLine,
  LineAction,
  WineColor,
  WineDraft,
} from "../api/types";
import { he } from "../i18n/he";
import { israelDay } from "./format";

/** The review form keeps what was typed, as strings; amounts are never computed here. */
export interface LineForm {
  /** Stable React key; also the server id, if it has one. */
  key: string;
  saved: InvoiceLine | null;
  raw: string;
  action: LineAction;
  wineId: string | null;
  quantity: string;
  unitCost: string;
  total: string;
  producer: string;
  name: string;
  vintage: string;
  color: WineColor | "";
  size: string;
  country: string;
  region: string;
  grapes: string;
}

export interface InvoiceForm {
  /** "" = a new supplier, named supplierName */
  supplierId: string;
  supplierName: string;
  number: string;
  date: string;
  vat: "unknown" | "net" | "gross";
  vatRate: string;
  subtotal: string;
  vatAmount: string;
  total: string;
  lines: LineForm[];
}

const VAT = { net: false, gross: true, unknown: null };
const text = (v: string | number | null | undefined) => v?.toString() ?? "";
const amount = (v: string | null | undefined) => text(v).replace(/\.00$/, "");

function lineForm(line: InvoiceLine | null, key: string): LineForm {
  const w: Partial<WineDraft> = line?.wine ?? {};
  return {
    key,
    saved: line,
    raw: line?.raw_text ?? "",
    action: line?.action ?? "match",
    wineId: line?.matched_wine_id ?? null,
    quantity: text(line?.quantity),
    unitCost: amount(line?.unit_cost),
    total: amount(line?.line_total),
    producer: text(w.producer),
    name: text(w.name),
    vintage: text(w.vintage),
    color: w.color ?? "",
    size: text(w.bottle_size_ml ?? 750),
    country: text(w.country),
    region: text(w.region),
    grapes: text(w.grapes),
  };
}

let added = 0;
export const newLine = () => lineForm(null, `new-${++added}`);

export function invoiceForm(i: Invoice): InvoiceForm {
  return {
    supplierId: i.supplier_id ?? "",
    supplierName: i.supplier_name ?? "",
    number: i.invoice_number ?? "",
    date: i.invoice_date ?? "",
    vat: i.prices_include_vat == null ? "unknown" : i.prices_include_vat ? "gross" : "net",
    vatRate: amount(i.vat_rate),
    subtotal: amount(i.subtotal_amount),
    vatAmount: amount(i.vat_amount),
    total: amount(i.total_amount),
    lines: i.lines.map((line) => lineForm(line, line.id)),
  };
}

export function invoiceInput(f: InvoiceForm): InvoiceInput {
  const orNull = (v: string) => v.trim() || null;
  const number = (v: string) => (v.trim() ? Number(v) : null);
  return {
    supplier_id: f.supplierId || null,
    supplier_name: orNull(f.supplierName),
    invoice_number: orNull(f.number),
    invoice_date: orNull(f.date),
    prices_include_vat: VAT[f.vat],
    vat_rate: orNull(f.vatRate),
    subtotal_amount: orNull(f.subtotal),
    vat_amount: orNull(f.vatAmount),
    total_amount: orNull(f.total),
    lines: f.lines.map((l) => ({
      id: l.saved?.id ?? null,
      raw_text: l.raw,
      action: l.action,
      quantity: number(l.quantity),
      unit_cost: orNull(l.unitCost),
      line_total: orNull(l.total),
      matched_wine_id: l.action === "match" ? l.wineId : null,
      wine: {
        producer: orNull(l.producer),
        name: orNull(l.name),
        vintage: number(l.vintage),
        color: l.color || null,
        country: orNull(l.country),
        region: orNull(l.region),
        grapes: orNull(l.grapes),
        bottle_size_ml: number(l.size),
      },
    })),
  };
}

type Errors<T> = Partial<Record<keyof T, string>>;
export interface FormErrors {
  invoice: Errors<InvoiceForm>;
  /** By line key; only lines with errors. */
  lines: Record<string, Errors<LineForm>>;
}

const COST = /^\d{1,7}(\.\d{1,2})?$/;
const TOTAL = /^-?\d{1,7}(\.\d{1,2})?$/;

/**
 * `complete` also asks for everything confirming needs. Without it only values that can't be
 * stored are errors, so half-done work can be saved.
 */
export function formErrors(f: InvoiceForm, complete: boolean): FormErrors {
  const invoice: Errors<InvoiceForm> = {};
  for (const key of ["subtotal", "vatAmount", "total"] as const)
    if (f[key].trim() && !TOTAL.test(f[key].trim())) invoice[key] = he.invoices.invalidAmount;
  const rate = f.vatRate.trim();
  if (rate && !(/^\d{1,3}(\.\d{1,2})?$/.test(rate) && Number(rate) <= 100))
    invoice.vatRate = he.invoices.invalidAmount;
  if (complete) {
    if (!f.supplierId && !f.supplierName.trim()) invoice.supplierName = he.common.required;
    if (f.vat === "unknown") invoice.vat = he.common.required;
    if (f.lines.every((l) => l.action === "skip")) invoice.lines = he.invoices.noLines;
  }

  const lines: FormErrors["lines"] = {};
  for (const l of f.lines) {
    const errors = lineErrors(l, complete && l.action !== "skip");
    if (Object.keys(errors).length > 0) lines[l.key] = errors;
  }
  return { invoice, lines };
}

function lineErrors(l: LineForm, complete: boolean): Errors<LineForm> {
  const e: Errors<LineForm> = {};
  const quantity = l.quantity.trim();
  if (quantity ? !/^-?\d{1,5}$/.test(quantity) : complete) e.quantity = he.invoices.invalidQuantity;
  if (complete && !(Number(quantity) > 0)) e.quantity = he.invoices.invalidQuantity;
  if (l.unitCost.trim() && !COST.test(l.unitCost.trim())) e.unitCost = he.invoices.invalidAmount;
  if (l.total.trim() && !TOTAL.test(l.total.trim())) e.total = he.invoices.invalidAmount;
  if (complete && l.action === "match" && !l.wineId) e.wineId = he.common.required;
  if (l.action !== "create") {
    // Hidden fields must still be storable.
    if (!/^\d{0,4}$/.test(l.vintage.trim())) e.vintage = he.wines.invalidVintage;
    if (!/^\d{0,5}$/.test(l.size.trim())) e.size = he.wines.invalidSize;
    return e;
  }
  const vintage = l.vintage.trim();
  const thisYear = Number(israelDay().slice(0, 4));
  if (vintage && !(/^\d{4}$/.test(vintage) && +vintage >= 1800 && +vintage <= thisYear))
    e.vintage = he.wines.invalidVintage;
  const size = l.size.trim();
  if ((size || complete) && !(/^\d+$/.test(size) && +size >= 50 && +size <= 30000))
    e.size = he.wines.invalidSize;
  if (complete) {
    if (!l.producer.trim()) e.producer = he.common.required;
    if (!l.name.trim()) e.name = he.common.required;
    if (!l.color) e.color = he.common.required;
  }
  return e;
}

export const hasErrors = (e: FormErrors) =>
  Object.keys(e.invoice).length > 0 || Object.keys(e.lines).length > 0;
