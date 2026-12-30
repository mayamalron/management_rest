import { useState } from "react";
import type { Wine } from "../api/types";
import { he } from "../i18n/he";
import { matchesWine } from "../lib/wines";
import { TextField } from "./form";
import { WineName } from "./WineName";

const MAX_RESULTS = 8;

/** Shows the chosen wine, or a search box to choose one. */
export function WinePicker({
  label,
  wines,
  value,
  onChange,
  warn,
  error,
}: {
  label: string;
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
          {label}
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
            {he.invoices.changeWine}
          </button>
        </div>
      </div>
    );
  const found = query.trim() ? wines.filter((w) => matchesWine(w, query)).slice(0, MAX_RESULTS) : [];
  return (
    <div>
      <TextField label={label} type="search" placeholder={he.invoices.findWine} value={query} onChange={setQuery} error={error} autoComplete="off" />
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
