import { type ChangeEvent, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { errorText } from "../api/client";
import { useCanEdit, useImportCheck, useImportColumns, useImportSales, useWines } from "../api/hooks";
import type {
  ColumnMapping,
  FileColumns,
  ImportCheck,
  ImportItem,
  SalesColumn,
  ServingUnit,
  Wine,
} from "../api/types";
import { linkButton, primaryButton, secondaryButton } from "../components/buttons";
import { FormError, LoadState, SelectField, TextField } from "../components/form";
import { Segmented } from "../components/Segmented";
import { useToast } from "../components/toastContext";
import { WinePicker } from "../components/WinePicker";
import { he } from "../i18n/he";
import { formatDate, formatILS, formatQuantity, israelDay } from "../lib/format";

const t = he.sales;
const COLUMNS: SalesColumn[] = ["item", "quantity", "date", "unit_price", "total"];

export function SalesImportPage() {
  const canEdit = useCanEdit();
  const { data, isError, refetch } = useWines();
  if (!canEdit) return <Navigate to="/wines" replace />;
  if (!data) return <LoadState isError={isError} onRetry={() => refetch()} />;
  return <SalesImport wines={data} />;
}

/** Three steps: choose a file, say which column is which, match the items with wines. */
function SalesImport({ wines }: { wines: Wine[] }) {
  const readColumns = useImportColumns();
  const [file, setFile] = useState<File | null>(null);
  const [mapping, setMapping] = useState<ColumnMapping | null>(null);
  const [soldOn, setSoldOn] = useState(() => israelDay(new Date(), 1));
  const check = useImportCheck();

  function onFile(e: ChangeEvent<HTMLInputElement>) {
    const chosen = e.target.files?.[0];
    e.target.value = "";
    if (!chosen) return;
    setFile(chosen);
    setMapping(null);
    check.reset();
    readColumns.mutate(chosen, { onSuccess: (r) => setMapping(r.mapping) });
  }

  const options = mapping && { mapping, sold_on: mapping.date == null ? soldOn : null };
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <Link to="/sales" className="text-sm text-brand-800 underline">
          {t.back}
        </Link>
        <h1 className="mt-1 text-2xl font-bold text-brand-900">{t.import}</h1>
      </div>
      {!check.data && (
        <div>
          <p className="mb-3 text-sm text-stone-500">{t.importHint}</p>
          <div className="flex flex-wrap items-center gap-3">
            <label className={`${mapping ? secondaryButton : primaryButton} cursor-pointer focus-within:ring-2 focus-within:ring-brand-600 focus-within:ring-offset-2`}>
              {readColumns.isPending ? t.readingFile : t.chooseFile}
              <input type="file" accept=".csv,.txt,.tsv,text/csv,text/plain" onChange={onFile} disabled={readColumns.isPending} className="sr-only" />
            </label>
            {file && <bdi className="text-stone-600">{file.name}</bdi>}
          </div>
        </div>
      )}
      {readColumns.error && <FormError>{errorText(readColumns.error)}</FormError>}
      {file && options && readColumns.data && !check.data && (
        <Columns
          columns={readColumns.data}
          mapping={options.mapping}
          onMapping={setMapping}
          soldOn={soldOn}
          onSoldOn={setSoldOn}
          pending={check.isPending}
          error={check.error}
          onNext={() => check.mutate({ file, options })}
        />
      )}
      {file && options && check.data && (
        <Items file={file} options={options} check={check.data} wines={wines} onBack={() => check.reset()} />
      )}
    </div>
  );
}

function Columns({
  columns: { header, sample, remembered },
  mapping,
  onMapping,
  soldOn,
  onSoldOn,
  pending,
  error,
  onNext,
}: {
  columns: FileColumns;
  mapping: ColumnMapping;
  onMapping: (m: ColumnMapping) => void;
  soldOn: string;
  onSoldOn: (day: string) => void;
  pending: boolean;
  error: unknown;
  onNext: () => void;
}) {
  const noDate = mapping.date == null;
  const badDate = noDate && (!soldOn || soldOn > israelDay());
  const ready = mapping.item != null && mapping.quantity != null && !badDate;
  return (
    <section className="space-y-4">
      <h2 className="text-lg font-bold text-brand-800">{t.columnsTitle}</h2>
      {remembered && <p className="text-sm text-stone-500">{t.remembered}</p>}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        {COLUMNS.map((c) => (
          <SelectField
            key={c}
            label={t.columns[c]}
            value={mapping[c]?.toString() ?? ""}
            onChange={(v) => onMapping({ ...mapping, [c]: v === "" ? null : Number(v) })}
            options={[
              { value: "", label: c === "item" || c === "quantity" ? t.chooseColumn : t.noColumn },
              ...header.map((name, i) => ({ value: String(i), label: name || `${i + 1}` })),
            ]}
          />
        ))}
        {noDate && (
          <TextField label={t.fileDate} type="date" value={soldOn} max={israelDay()} onChange={onSoldOn} error={badDate ? t.invalidDate : undefined} />
        )}
      </div>
      {mapping.unit_price == null && mapping.total == null && (
        <p className="text-sm text-stone-500">{t.noPriceHint}</p>
      )}
      <div className="overflow-x-auto rounded-xl border border-stone-200 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-stone-50">
            <tr>
              {header.map((name, i) => (
                <th key={i} className="px-3 py-2 text-start font-medium whitespace-nowrap">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sample.map((row, i) => (
              <tr key={i} className="border-t border-stone-100">
                {header.map((_, j) => (
                  <td key={j} className="px-3 py-2 whitespace-nowrap">
                    <bdi>{row[j]}</bdi>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {error ? <FormError>{errorText(error)}</FormError> : null}
      <button type="button" className={primaryButton} disabled={!ready || pending} onClick={onNext}>
        {pending ? t.checking : t.next}
      </button>
    </section>
  );
}

/** null = left out. An empty string = to be matched, but no wine chosen yet. */
type Choice = { wineId: string | null; unit: ServingUnit };

function Items({
  file,
  options,
  check,
  wines,
  onBack,
}: {
  file: File;
  options: { mapping: ColumnMapping; sold_on: string | null };
  check: ImportCheck;
  wines: Wine[];
  onBack: () => void;
}) {
  const navigate = useNavigate();
  const toast = useToast();
  const send = useImportSales();
  const [query, setQuery] = useState("");
  const [choices, setChoices] = useState<Record<string, Choice>>(() =>
    Object.fromEntries(check.items.map((i) => [i.key, { wineId: i.wine_id, unit: i.unit }])),
  );
  const change = (key: string, changes: Partial<Choice>) =>
    setChoices({ ...choices, [key]: { ...choices[key]!, ...changes } });

  const suggested = (i: ImportItem) => choices[i.key]!.wineId === i.wine_id;
  const matched = check.items
    .filter((i) => choices[i.key]!.wineId !== null)
    // Guesses first: those are the ones to look at. The order doesn't change while matching.
    .sort((a, b) => Number(a.sure) - Number(b.sure));
  const leftOut = check.items.filter((i) => choices[i.key]!.wineId === null);
  const found = leftOut.filter((i) => i.name.toLowerCase().includes(query.trim().toLowerCase()));
  const unfinished = matched.some((i) => choices[i.key]!.wineId === "");

  const submit = () =>
    send.mutate(
      {
        file,
        options: {
          ...options,
          choices: check.items.map((i) => ({
            key: i.key,
            wine_id: choices[i.key]!.wineId,
            unit: choices[i.key]!.unit,
          })),
        },
      },
      {
        onSuccess: () => {
          toast({ text: t.imported });
          navigate("/sales");
        },
      },
    );

  return (
    <section className="space-y-4">
      <h2 className="text-lg font-bold text-brand-800">{t.itemsTitle}</h2>
      <p className="text-stone-600">
        {t.rows(check.row_count)}
        {check.first_day && check.last_day && (
          <>
            {" · "}
            <span className="num">{formatDate(check.first_day)}</span>
            {check.last_day !== check.first_day && (
              <>
                {" – "}
                <span className="num">{formatDate(check.last_day)}</span>
              </>
            )}
          </>
        )}
      </p>
      {(check.already_imported > 0 || check.problem_count > 0) && (
        <div className="space-y-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {check.already_imported > 0 && <p>{t.alreadyImported}</p>}
          {check.problem_count > 0 && (
            <div>
              {t.problems(check.problem_count)}
              <ul className="list-inside list-disc">
                {check.problems.map((p) => (
                  <li key={p.line}>
                    {t.problemLine(p.line)}: {t.problemCodes[p.code] ?? p.code}
                  </li>
                ))}
                {check.problem_count > check.problems.length && <li>…</li>}
              </ul>
            </div>
          )}
        </div>
      )}

      <h3 className="font-bold">{t.matched(matched.length)}</h3>
      <ul className="space-y-3">
        {matched.map((i) => (
          <li key={i.key} aria-label={i.name} className="space-y-3 rounded-xl border border-stone-200 bg-white p-4">
            <div className="flex items-start justify-between gap-3">
              <ItemSummary item={i} />
              <button type="button" onClick={() => change(i.key, { wineId: null })} className={`${linkButton} shrink-0 text-sm`}>
                {t.leaveOut}
              </button>
            </div>
            <div className="grid items-end gap-3 sm:grid-cols-[1fr_auto]">
              <WinePicker
                label={t.wine}
                wines={wines}
                value={choices[i.key]!.wineId}
                onChange={(id) => change(i.key, { wineId: id ?? "" })}
                warn={!i.sure && suggested(i) ? t.checkMatch : undefined}
              />
              <Segmented
                label={t.unit}
                value={choices[i.key]!.unit}
                onChange={(unit) => change(i.key, { unit })}
                options={(["bottle", "glass"] as const).map((u) => ({ value: u, label: t.units[u] }))}
              />
            </div>
          </li>
        ))}
      </ul>

      {leftOut.length > 0 && (
        <details className="rounded-xl border border-stone-200 bg-white p-4" open={matched.length === 0}>
          <summary className="cursor-pointer font-bold">{t.leftOut(leftOut.length)}</summary>
          <p className="my-2 text-sm text-stone-500">{t.leftOutHint}</p>
          <TextField label={t.findItem} type="search" value={query} onChange={setQuery} autoComplete="off" />
          <ul className="mt-2 divide-y divide-stone-100">
            {found.map((i) => (
              <li key={i.key} className="flex items-center justify-between gap-3 py-1">
                <ItemSummary item={i} />
                <button type="button" onClick={() => change(i.key, { wineId: "" })} className={`${linkButton} shrink-0 text-sm`}>
                  {t.assign}
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}

      {unfinished && <p className="text-sm text-amber-800">{t.unmatched}</p>}
      {send.error && <FormError>{errorText(send.error)}</FormError>}
      <div className="flex flex-wrap gap-3">
        <button type="button" className={primaryButton} disabled={send.isPending || unfinished || matched.length === 0} onClick={submit}>
          {send.isPending ? t.importing : t.submitImport}
        </button>
        <button type="button" className={secondaryButton} disabled={send.isPending} onClick={onBack}>
          {t.backStep}
        </button>
      </div>
    </section>
  );
}

function ItemSummary({ item }: { item: ImportItem }) {
  return (
    <span className="min-w-0">
      <bdi className="font-medium">{item.name}</bdi>
      <span className="block text-sm text-stone-500">
        {t.quantity}: <span className="num">{formatQuantity(item.quantity)}</span>
        {item.total && (
          <>
            {" · "}
            <span className="num">{formatILS(item.total)}</span>
          </>
        )}
      </span>
    </span>
  );
}
