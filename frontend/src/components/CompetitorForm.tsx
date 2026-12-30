import { type FormEvent, useState } from "react";
import { errorText } from "../api/client";
import { useCompetitorPrices, useSaveCompetitorPrice } from "../api/hooks";
import type { ServingUnit, Wine } from "../api/types";
import { he } from "../i18n/he";
import { israelDay, isPrice } from "../lib/format";
import { FormActions, FormError, TextField } from "./form";
import { Segmented } from "./Segmented";
import { useToast } from "./toastContext";
import { WinePicker } from "./WinePicker";

const t = he.competitors;

/** Adds a price seen in another restaurant, for one wine or for any. */
export function CompetitorForm({
  wineId,
  wines,
  onDone,
}: {
  wineId?: string;
  /** To choose from, when the wine isn't given. */
  wines?: Wine[];
  onDone: () => void;
}) {
  const toast = useToast();
  const save = useSaveCompetitorPrice();
  const { data: known } = useCompetitorPrices();
  const [name, setName] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [price, setPrice] = useState("");
  const [unit, setUnit] = useState<ServingUnit>("bottle");
  const [day, setDay] = useState(() => israelDay());
  const [source, setSource] = useState("");
  const [submitted, setSubmitted] = useState(false);

  const wine = wineId ?? picked;
  const errors = {
    name: name.trim() ? undefined : he.common.required,
    price: isPrice(price) ? undefined : he.wines.invalidPrice,
    day: day && day <= israelDay() ? undefined : he.sales.invalidDate,
    wine: wine || text.trim() ? undefined : t.needWine,
  };
  const shown: Partial<typeof errors> = submitted ? errors : {};

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitted(true);
    if (Object.values(errors).some(Boolean)) return;
    save.mutate(
      {
        competitor_name: name,
        wine_id: wine,
        wine_text: text.trim() || null,
        price: price.trim(),
        unit,
        observed_on: day,
        source: source.trim() || null,
      },
      {
        onSuccess: () => {
          toast({ text: t.saved });
          onDone();
        },
      },
    );
  }

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4 rounded-xl border border-stone-200 bg-white p-4">
      {wines && (
        <div className="grid gap-4 sm:grid-cols-2">
          <WinePicker label={t.wine} wines={wines} value={picked} onChange={setPicked} error={shown.wine} />
          {!picked && <TextField label={t.wineText} value={text} onChange={setText} maxLength={300} />}
        </div>
      )}
      <div className="grid items-start gap-4 sm:grid-cols-2">
        <TextField label={t.name} value={name} onChange={setName} error={shown.name} list="competitor-names" maxLength={200} />
        <TextField label={t.price} value={price} onChange={setPrice} error={shown.price} inputMode="decimal" />
        <div>
          <p className="mb-1 text-sm font-medium text-stone-700">{t.unit}</p>
          <Segmented
            label={t.unit}
            value={unit}
            onChange={setUnit}
            options={(["bottle", "glass"] as const).map((u) => ({ value: u, label: he.sales.units[u] }))}
          />
        </div>
        <TextField label={t.date} type="date" value={day} max={israelDay()} onChange={setDay} error={shown.day} />
        <div className="sm:col-span-2">
          <TextField label={t.source} hint={he.wines.optional} value={source} onChange={setSource} maxLength={1000} />
        </div>
        <datalist id="competitor-names">
          {[...new Set(known?.map((p) => p.competitor_name))].map((n) => (
            <option key={n} value={n} />
          ))}
        </datalist>
      </div>
      {save.error && <FormError>{errorText(save.error)}</FormError>}
      <FormActions saving={save.isPending} onCancel={onDone} />
    </form>
  );
}
