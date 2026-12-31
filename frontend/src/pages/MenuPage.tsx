import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { errorText } from "../api/client";
import {
  menuFileUrl,
  useCanEdit,
  useGenerateMenu,
  useMenu,
  useMenuPreview,
  useSaveMenuSettings,
} from "../api/hooks";
import type { GeneratedMenu, MenuSettings, PageFormat } from "../api/types";
import { FormError, LoadState, SelectField, TextField } from "../components/form";
import { useToast } from "../components/toastContext";
import { he } from "../i18n/he";
import { formatDate } from "../lib/format";

const secondaryButton =
  "inline-flex min-h-11 items-center rounded-lg border border-stone-300 bg-white px-4 text-sm text-stone-700 hover:bg-stone-100";

export function MenuPage() {
  const { data: menu, isError, refetch } = useMenu();
  const canEdit = useCanEdit();
  const generate = useGenerateMenu();
  const toast = useToast();
  const latest = menu?.history[0];
  const hasWines = menu?.sections.some((s) => s.wines.some((w) => !w.sold_out)) ?? false;

  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-4 flex items-center justify-between gap-4">
        <h1 className="text-2xl font-bold text-brand-900">{he.menu.title}</h1>
        {canEdit && hasWines && (
          <button
            type="button"
            disabled={generate.isPending}
            onClick={() =>
              generate.mutate(undefined, {
                onSuccess: () => toast({ text: he.menu.generated }),
                onError: (e) => toast({ text: errorText(e), error: true }),
              })
            }
            className="min-h-11 rounded-lg bg-brand-800 px-5 font-medium text-white hover:bg-brand-700 disabled:opacity-60"
          >
            {generate.isPending ? he.menu.generating : he.menu.generate}
          </button>
        )}
      </div>

      {!menu && <LoadState isError={isError} onRetry={() => refetch()} />}
      {menu && (
        <>
          <div className="mb-6 flex flex-wrap items-center gap-3">
            <p className={!latest || menu.up_to_date ? "text-stone-600" : "text-amber-800"}>
              {!latest ? he.menu.never : menu.up_to_date ? he.menu.upToDate : he.menu.outOfDate}
            </p>
            {latest && (
              <a href={menuFileUrl(latest.id)} target="_blank" rel="noreferrer" className={secondaryButton}>
                {he.menu.open}
              </a>
            )}
            {canEdit && (
              <Link to="/menu/wines" className={secondaryButton}>
                {he.menu.chooseWines}
              </Link>
            )}
            {canEdit && hasWines && (
              <Link to="/menu/order" className={secondaryButton}>
                {he.menu.arrange}
              </Link>
            )}
          </div>
          {/* Above the preview, which can be many pages long. */}
          {canEdit && (
            <Fold title={he.menu.settings}>
              <SettingsForm settings={menu.settings} />
            </Fold>
          )}
          {menu.history.length > 0 && (
            <Fold title={he.menu.history}>
              <History items={menu.history} />
            </Fold>
          )}
          {hasWines ? <Preview /> : <p className="mt-6 text-stone-500">{he.menu.empty}</p>}
        </>
      )}
    </div>
  );
}

function Fold({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="mb-3 rounded-xl border border-stone-200 bg-white">
      <summary className="min-h-11 cursor-pointer px-4 py-3 font-medium text-brand-800">
        {title}
      </summary>
      {children}
    </details>
  );
}

interface PreviewInfo {
  height: number;
  pages: number;
  blank: number;
  fit: number;
}

/** The real menu document in a sandboxed frame. It reports its height and page count. */
function Preview() {
  const { data: html, isError, refetch } = useMenuPreview();
  const frame = useRef<HTMLIFrameElement>(null);
  const [info, setInfo] = useState<PreviewInfo | null>(null);

  useEffect(() => {
    const onMessage = (e: MessageEvent) => {
      if (!frame.current || e.source !== frame.current.contentWindow) return;
      if (e.data?.type === "menu-preview") setInfo(e.data as PreviewInfo);
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, []);

  const notes = info && [
    he.menu.pages(info.pages) + (info.blank ? ` (${he.menu.blank(info.blank)})` : ""),
    ...(info.fit < 1 ? [he.menu.shrunk(Math.round((1 - info.fit) * 100))] : []),
  ];

  return (
    <section className="mt-6">
      <div className="mb-2 flex flex-wrap items-baseline gap-x-3">
        <h2 className="text-lg font-bold text-brand-800">{he.menu.preview}</h2>
        {notes && <p className="text-sm text-stone-500">{notes.join(" · ")}</p>}
      </div>
      {html === undefined ? (
        <LoadState isError={isError} onRetry={() => refetch()} />
      ) : (
        <iframe
          ref={frame}
          title={he.menu.preview}
          sandbox="allow-scripts"
          srcDoc={html}
          style={{ height: info?.height ?? 600 }}
          className="block w-full rounded-xl bg-stone-200"
        />
      )}
    </section>
  );
}

const FORMATS = Object.entries(he.menu.formats).map(([value, label]) => ({
  value: value as PageFormat,
  label,
}));

function SettingsForm({ settings }: { settings: MenuSettings }) {
  const save = useSaveMenuSettings();
  const toast = useToast();
  const [title, setTitle] = useState(settings.title);
  const [format, setFormat] = useState(settings.page_format);
  const [width, setWidth] = useState(String(settings.width_mm ?? 148));
  const [height, setHeight] = useState(String(settings.height_mm ?? 210));
  const [checked, setChecked] = useState(false);

  const custom = format === "custom";
  const badSize = (v: string) => !/^\d+$/.test(v) || Number(v) < 100 || Number(v) > 600;
  const sizeError = (v: string) => (checked && badSize(v) ? he.menu.invalidSize : undefined);
  const hint = he.menu.formatHints[format];

  function submit(e: FormEvent) {
    e.preventDefault();
    setChecked(true);
    if (!title.trim() || (custom && (badSize(width) || badSize(height)))) return;
    save.mutate(
      {
        title,
        page_format: format,
        width_mm: custom ? Number(width) : null,
        height_mm: custom ? Number(height) : null,
      },
      { onSuccess: () => toast({ text: he.menu.settingsSaved }) },
    );
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-4 px-4 pb-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label={he.menu.coverTitle}
          value={title}
          maxLength={100}
          onChange={setTitle}
          error={checked && !title.trim() ? he.common.required : undefined}
        />
        <SelectField
          label={he.menu.format}
          value={format}
          options={FORMATS}
          onChange={setFormat}
        />
        {custom && (
          <>
            <TextField
              label={he.menu.width}
              value={width}
              inputMode="numeric"
              onChange={setWidth}
              error={sizeError(width)}
            />
            <TextField
              label={he.menu.height}
              value={height}
              inputMode="numeric"
              onChange={setHeight}
              error={sizeError(height)}
            />
          </>
        )}
      </div>
      {hint && <p className="text-sm text-stone-600">{hint}</p>}
      {save.isError && <FormError>{errorText(save.error)}</FormError>}
      <button
        type="submit"
        disabled={save.isPending}
        className="min-h-11 rounded-lg bg-brand-800 px-6 font-medium text-white hover:bg-brand-700 disabled:opacity-60"
      >
        {save.isPending ? he.common.saving : he.common.save}
      </button>
    </form>
  );
}

function History({ items }: { items: GeneratedMenu[] }) {
  return (
    <ul className="divide-y divide-stone-200 border-t border-stone-200">
      {items.map((m) => (
        <li key={m.id}>
          <a
            href={menuFileUrl(m.id)}
            target="_blank"
            rel="noreferrer"
            className="flex flex-wrap items-baseline justify-between gap-x-4 px-4 py-3 hover:bg-stone-50"
          >
            <span className="font-medium text-brand-800 underline">
              <span className="num">{formatDate(m.created_at)}</span>
            </span>
            <span className="text-sm text-stone-500">
              {he.menu.wines(m.wine_count)} · {he.menu.pages(m.page_count)}
              {m.created_by && (
                <>
                  {" "}
                  · {he.menu.by} <bdi>{m.created_by}</bdi>
                </>
              )}
            </span>
          </a>
        </li>
      ))}
    </ul>
  );
}
