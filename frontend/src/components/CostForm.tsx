import { useState } from "react";
import { errorText } from "../api/client";
import { useAddCost } from "../api/hooks";
import type { Wine } from "../api/types";
import { he } from "../i18n/he";
import { isPrice } from "../lib/format";
import { wineLabel } from "../lib/wines";
import { useToast } from "./toastContext";

const t = he.pricing;

/** Enter what a bottle costs now. Earlier costs are kept as history. */
export function CostForm({ wine }: { wine: Wine }) {
  const toast = useToast();
  const add = useAddCost();
  const [cost, setCost] = useState("");
  return (
    <form
      className="flex items-center gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (!isPrice(cost)) return;
        add.mutateAsync({ wineId: wine.id, cost: cost.trim() }).then(
          () => {
            setCost("");
            toast({ text: t.costSaved });
          },
          (e: unknown) => toast({ text: errorText(e), error: true }),
        );
      }}
    >
      <input
        aria-label={t.costFor(wineLabel(wine))}
        placeholder="₪"
        value={cost}
        onChange={(e) => setCost(e.target.value)}
        inputMode="decimal"
        autoComplete="off"
        className="num min-h-11 w-24 rounded-lg border border-stone-300 bg-white px-3 text-base outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
      />
      <button
        type="submit"
        disabled={!isPrice(cost) || add.isPending}
        className="min-h-11 rounded-lg bg-brand-800 px-4 font-medium text-white hover:bg-brand-700 disabled:opacity-40"
      >
        {he.common.save}
      </button>
    </form>
  );
}
