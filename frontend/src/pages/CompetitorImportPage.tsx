import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { errorText } from "../api/client";
import {
  useCanEdit,
  useCompetitorCheck,
  useCompetitorColumns,
  useImportCompetitors,
  useWines,
} from "../api/hooks";
import type { CompetitorCheck, CompetitorImportOptions, CompetitorMapping, Wine } from "../api/types";
import { primaryButton, secondaryButton } from "../components/buttons";
import { FormError, LoadState, TextField } from "../components/form";
import { ColumnSelects, FileChooser, RowProblems, SampleTable } from "../components/importParts";
import { useToast } from "../components/toastContext";
import { WinePicker } from "../components/WinePicker";
import { he } from "../i18n/he";
import { israelDay } from "../lib/format";

const t = he.competitors;

export function CompetitorImportPage() {
  const canEdit = useCanEdit();
  const { data, isError, refetch } = useWines();
  if (!canEdit) return <Navigate to="/wines" replace />;
  if (!data) return <LoadState isError={isError} onRetry={() => refetch()} />;
  return <CompetitorImport wines={data} />;
}

/** Three steps, as in the sales import: choose a file, its columns, and match the wines. */
function CompetitorImport({ wines }: { wines: Wine[] }) {
  const columns = useCompetitorColumns();
  const check = useCompetitorCheck();
  const [file, setFile] = useState<File | null>(null);
  const [mapping, setMapping] = useState<CompetitorMapping | null>(null);
  const [name, setName] = useState("");
  const [day, setDay] = useState(() => israelDay());

  function onFile(chosen: File) {
    setFile(chosen);
    setMapping(null);
    check.reset();
    columns.mutate(chosen, { onSuccess: (r) => setMapping(r.mapping) });
  }

  const needsName = mapping?.competitor == null;
  const needsDay = mapping?.date == null;
  const badDay = needsDay && (!day || day > israelDay());
  const ready = mapping?.wine != null && mapping.price != null && !badDay && !(needsName && !name.trim());
  const options: CompetitorImportOptions | null = mapping && {
    mapping,
    competitor_name: needsName ? name.trim() || null : null,
    observed_on: needsDay ? day : null,
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <Link to="/pricing/competitors" className="text-sm text-brand-800 underline">
          {t.title}
        </Link>
        <h1 className="mt-1 text-2xl font-bold text-brand-900">{t.import}</h1>
      </div>
      {!check.data && (
        <div className="space-y-3">
          <p className="text-sm text-stone-500">{t.importHint}</p>
          <FileChooser file={file} reading={columns.isPending} chosen={mapping !== null} onFile={onFile} />
        </div>
      )}
      {columns.error && <FormError>{errorText(columns.error)}</FormError>}
      {file && options && columns.data && !check.data && (
        <section className="space-y-4">
          <h2 className="text-lg font-bold text-brand-800">{he.sales.columnsTitle}</h2>
          <ColumnSelects
            columns={t.columns}
            required={["wine", "price"]}
            header={columns.data.header}
            mapping={options.mapping}
            onMapping={setMapping}
          >
            {needsName && <TextField label={t.fileCompetitor} value={name} onChange={setName} maxLength={200} />}
            {needsDay && (
              <TextField label={t.date} type="date" value={day} max={israelDay()} onChange={setDay} error={badDay ? he.sales.invalidDate : undefined} />
            )}
          </ColumnSelects>
          <SampleTable header={columns.data.header} sample={columns.data.sample} />
          {check.error && <FormError>{errorText(check.error)}</FormError>}
          <button type="button" className={primaryButton} disabled={!ready || check.isPending} onClick={() => check.mutate({ file, options })}>
            {check.isPending ? he.sales.checking : he.sales.next}
          </button>
        </section>
      )}
      {file && options && check.data && (
        <Items file={file} options={options} check={check.data} wines={wines} onBack={() => check.reset()} />
      )}
    </div>
  );
}

function Items({
  file,
  options,
  check,
  wines,
  onBack,
}: {
  file: File;
  options: CompetitorImportOptions;
  check: CompetitorCheck;
  wines: Wine[];
  onBack: () => void;
}) {
  const navigate = useNavigate();
  const toast = useToast();
  const send = useImportCompetitors();
  const [choices, setChoices] = useState<Record<string, string | null>>(() =>
    Object.fromEntries(check.items.map((i) => [i.key, i.wine_id])),
  );
  // Guesses first: those are the ones to look at. The order doesn't change while matching.
  const order = (i: CompetitorCheck["items"][number]) => (i.sure ? 2 : i.wine_id ? 0 : 1);
  const items = [...check.items].sort((a, b) => order(a) - order(b));

  const submit = () =>
    send.mutate(
      {
        file,
        options: {
          ...options,
          choices: check.items.map((i) => ({ key: i.key, wine_id: choices[i.key] ?? null })),
        },
      },
      {
        onSuccess: (r) => {
          toast({ text: t.imported(r.added, r.already_there) });
          navigate("/pricing/competitors");
        },
      },
    );

  return (
    <section className="space-y-4">
      <h2 className="text-lg font-bold text-brand-800">{t.itemsTitle}</h2>
      <p className="text-sm text-stone-500">{items.length > 0 ? t.itemsHint : t.noRows}</p>
      {check.problem_count > 0 && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <RowProblems problems={check.problems} count={check.problem_count} />
        </div>
      )}
      <ul className="space-y-3">
        {items.map((i) => (
          <li key={i.key} aria-label={i.name} className="space-y-2 rounded-xl border border-stone-200 bg-white p-4">
            <p>
              <bdi className="font-medium">{i.name}</bdi>{" "}
              <span className="text-sm text-stone-500">{t.prices(i.count)}</span>
            </p>
            <WinePicker
              label={t.wine}
              wines={wines}
              value={choices[i.key] ?? null}
              onChange={(id) => setChoices({ ...choices, [i.key]: id })}
              warn={!i.sure && i.wine_id && choices[i.key] === i.wine_id ? he.sales.checkMatch : undefined}
            />
          </li>
        ))}
      </ul>
      {send.error && <FormError>{errorText(send.error)}</FormError>}
      <div className="flex flex-wrap gap-3">
        <button type="button" className={primaryButton} disabled={send.isPending || items.length === 0} onClick={submit}>
          {send.isPending ? he.sales.importing : t.submit}
        </button>
        <button type="button" className={secondaryButton} disabled={send.isPending} onClick={onBack}>
          {he.sales.backStep}
        </button>
      </div>
    </section>
  );
}
