import { useState } from "react";
import { Navigate, useNavigate } from "react-router";
import { ApiError, errorText } from "../api/client";
import { useCanEdit, useMe, useMenu, useSaveMenuOrder } from "../api/hooks";
import type { MenuSection, MenuWine } from "../api/types";
import { FormActions, LoadState } from "../components/form";
import { DownIcon, UpIcon } from "../components/icons";
import { useToast } from "../components/toastContext";
import { he } from "../i18n/he";
import { groupsOf, moved, withGroups } from "../lib/menuOrder";

export function MenuOrderPage() {
  const { data: me } = useMe();
  const canEdit = useCanEdit();
  const { data: menu, isError, isFetchedAfterMount, refetch } = useMenu();
  // Bumped to throw away the edits and start again from the server's menu.
  const [version, setVersion] = useState(0);

  if (me && !canEdit) return <Navigate to="/menu" replace />;
  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="text-2xl font-bold text-brand-900">{he.menu.arrangeTitle}</h1>
      <p className="mt-1 mb-5 text-stone-600">{he.menu.arrangeHint}</p>
      {menu && isFetchedAfterMount ? (
        <Editor
          key={version}
          initial={menu.sections}
          onConflict={() => refetch().then(() => setVersion((v) => v + 1))}
        />
      ) : (
        <LoadState isError={isError} onRetry={() => refetch()} />
      )}
    </div>
  );
}

function Editor({ initial, onConflict }: { initial: MenuSection[]; onConflict: () => void }) {
  const [sections, setSections] = useState(initial);
  const save = useSaveMenuOrder();
  const toast = useToast();
  const navigate = useNavigate();

  const change = (i: number, section: MenuSection) =>
    setSections(sections.map((s, j) => (j === i ? section : s)));

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(sections, {
          onSuccess: () => {
            toast({ text: he.menu.orderSaved });
            navigate("/menu");
          },
          onError: (err) => {
            toast({ text: errorText(err), error: true });
            if (err instanceof ApiError && err.detail === "menu_changed") onConflict();
          },
        });
      }}
    >
      <ol className="mb-6 space-y-4">
        {sections.map((s, i) => (
          <li key={s.name} className="rounded-xl border border-stone-200 bg-white p-4">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-lg font-bold text-brand-800">{s.name}</h2>
              <MoveButtons
                what={s.name}
                index={i}
                count={sections.length}
                onMove={(by) => setSections(moved(sections, i, by))}
              />
            </div>
            <label className="flex min-h-11 items-center gap-3">
              <input
                type="checkbox"
                checked={s.by_country}
                onChange={(e) => {
                  const next = { ...s, by_country: e.target.checked };
                  change(i, withGroups(next, groupsOf(next)));
                }}
                className="size-5 accent-brand-800"
              />
              {he.menu.byCountry}
            </label>
            <details>
              <summary className="flex min-h-11 cursor-pointer items-center text-brand-800 underline">
                {he.menu.showWines(s.wines.length)}
              </summary>
              <Wines section={s} onChange={(next) => change(i, next)} />
            </details>
          </li>
        ))}
      </ol>
      <FormActions saving={save.isPending} onCancel={() => navigate("/menu")} />
    </form>
  );
}

const label = (w: MenuWine) => [w.name, w.vintage, w.producer].filter(Boolean).join(" ");

/** With country headings, wines move inside their country and countries move as a block. */
function Wines({ section, onChange }: { section: MenuSection; onChange: (s: MenuSection) => void }) {
  const groups = groupsOf(section);
  return groups.map((g, gi) => (
    <div key={g.country ?? ""} className="mt-3">
      {section.by_country && (
        <div className="flex items-center justify-between gap-3 border-b border-brand-200">
          <h3 className="font-medium text-brand-800">{g.country ?? he.menu.noCountry}</h3>
          {g.country && (
            <MoveButtons
              what={g.country}
              // Wines without a country are always printed first.
              index={gi - (groups[0]!.country ? 0 : 1)}
              count={groups.length - (groups[0]!.country ? 0 : 1)}
              onMove={(by) => onChange(withGroups(section, moved(groups, gi, by)))}
            />
          )}
        </div>
      )}
      <ol className="divide-y divide-stone-100">
        {g.wines.map((w, wi) => (
          <li key={w.listing_id} className="flex items-center justify-between gap-3">
            <span className={w.sold_out ? "text-stone-400" : undefined}>
              <bdi>{w.name}</bdi>
              {w.vintage && <span className="num"> {w.vintage}</span>} · <bdi>{w.producer}</bdi>
              {w.sold_out && ` (${he.wines.soldOut})`}
            </span>
            <MoveButtons
              what={label(w)}
              index={wi}
              count={g.wines.length}
              onMove={(by) => {
                const wines = moved(g.wines, wi, by);
                onChange(withGroups(section, groups.map((x) => (x === g ? { ...g, wines } : x))));
              }}
            />
          </li>
        ))}
      </ol>
    </div>
  ));
}

function MoveButtons({
  what,
  index,
  count,
  onMove,
}: {
  what: string;
  index: number;
  count: number;
  onMove: (by: -1 | 1) => void;
}) {
  const className =
    "flex size-11 items-center justify-center rounded-lg text-brand-800 hover:bg-brand-50 disabled:text-stone-300 disabled:hover:bg-transparent";
  return (
    <span className="flex shrink-0">
      <button
        type="button"
        aria-label={he.menu.up(what)}
        disabled={index === 0}
        onClick={() => onMove(-1)}
        className={className}
      >
        <UpIcon className="size-5" />
      </button>
      <button
        type="button"
        aria-label={he.menu.down(what)}
        disabled={index === count - 1}
        onClick={() => onMove(1)}
        className={className}
      >
        <DownIcon className="size-5" />
      </button>
    </span>
  );
}
