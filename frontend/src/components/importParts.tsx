import type { ChangeEvent, ReactNode } from "react";
import { he } from "../i18n/he";
import { primaryButton, secondaryButton } from "./buttons";
import { SelectField } from "./form";

const t = he.sales;

/** The steps shared by every CSV import: choose a file, choose columns, see what was left out. */
export function FileChooser({
  file,
  reading,
  chosen,
  onFile,
}: {
  file: File | null;
  reading: boolean;
  chosen: boolean;
  onFile: (file: File) => void;
}) {
  function change(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (file) onFile(file);
  }
  return (
    <div className="flex flex-wrap items-center gap-3">
      <label className={`${chosen ? secondaryButton : primaryButton} cursor-pointer focus-within:ring-2 focus-within:ring-brand-600 focus-within:ring-offset-2`}>
        {reading ? t.readingFile : t.chooseFile}
        <input type="file" accept=".csv,.txt,.tsv,text/csv,text/plain" onChange={change} disabled={reading} className="sr-only" />
      </label>
      {file && <bdi className="text-stone-600">{file.name}</bdi>}
    </div>
  );
}

export function ColumnSelects<C extends string>({
  columns,
  required,
  header,
  mapping,
  onMapping,
  children,
}: {
  columns: Record<C, string>;
  required: NoInfer<C>[];
  header: string[];
  mapping: Record<NoInfer<C>, number | null>;
  onMapping: (mapping: Record<NoInfer<C>, number | null>) => void;
  /** Fields for what no column holds. */
  children?: ReactNode;
}) {
  return (
    <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
      {(Object.keys(columns) as C[]).map((c) => (
        <SelectField
          key={c}
          label={columns[c]}
          value={mapping[c]?.toString() ?? ""}
          onChange={(v) => onMapping({ ...mapping, [c]: v === "" ? null : Number(v) })}
          options={[
            { value: "", label: required.includes(c) ? t.chooseColumn : t.noColumn },
            ...header.map((name, i) => ({ value: String(i), label: name || `${i + 1}` })),
          ]}
        />
      ))}
      {children}
    </div>
  );
}

export function SampleTable({ header, sample }: { header: string[]; sample: string[][] }) {
  return (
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
  );
}

export function RowProblems({
  problems,
  count,
}: {
  problems: { line: number; code: string }[];
  count: number;
}) {
  return (
    <div>
      {t.problems(count)}
      <ul className="list-inside list-disc">
        {problems.map((p) => (
          <li key={p.line}>
            {t.problemLine(p.line)}: {t.problemCodes[p.code] ?? p.code}
          </li>
        ))}
        {count > problems.length && <li>…</li>}
      </ul>
    </div>
  );
}
