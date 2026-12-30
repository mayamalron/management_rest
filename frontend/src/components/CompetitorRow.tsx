import type { ReactNode } from "react";
import { errorText } from "../api/client";
import { useDeleteCompetitorPrice, useSaveCompetitorPrice } from "../api/hooks";
import type { CompetitorPrice } from "../api/types";
import { he } from "../i18n/he";
import { formatDate, formatILS } from "../lib/format";
import { linkButton } from "./buttons";
import { useToast } from "./toastContext";

const t = he.competitors;

/** One price seen in another restaurant. Deleting can be undone. */
export function CompetitorRow({ price: p, children }: { price: CompetitorPrice; children?: ReactNode }) {
  const toast = useToast();
  const remove = useDeleteCompetitorPrice();
  const save = useSaveCompetitorPrice();
  const fail = (e: unknown) => toast({ text: errorText(e), error: true });

  function onDelete() {
    const { id, ...again } = p;
    remove.mutateAsync(id).then(
      () => toast({ text: t.deleted, undo: () => void save.mutateAsync(again).catch(fail) }),
      fail,
    );
  }

  return (
    <div className="flex items-start justify-between gap-4 py-2">
      <div className="min-w-0">
        {children}
        <p>
          <bdi className="font-medium">{p.competitor_name}</bdi>
          {" · "}
          <span className="num">{formatILS(p.price)}</span> {he.sales.units[p.unit]}
        </p>
        <p className="text-sm break-words text-stone-500">
          <span className="num">{formatDate(p.observed_on)}</span>
          {p.source && (
            <>
              {" · "}
              {/^https?:\/\//i.test(p.source) ? (
                <a href={p.source} target="_blank" rel="noreferrer" className="underline" dir="ltr">
                  {p.source.replace(/^https?:\/\/(www\.)?/i, "").slice(0, 40)}
                </a>
              ) : (
                <bdi>{p.source}</bdi>
              )}
            </>
          )}
        </p>
      </div>
      <button
        type="button"
        aria-label={t.deleteLabel(p.competitor_name, formatILS(p.price))}
        disabled={remove.isPending}
        onClick={onDelete}
        className={`${linkButton} shrink-0 text-sm`}
      >
        {t.delete}
      </button>
    </div>
  );
}
