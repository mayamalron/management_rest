import type { ComponentType, SVGProps } from "react";
import { NavLink, Outlet } from "react-router";
import { useCanEdit, useLogout, useMe } from "../api/hooks";
import { he } from "../i18n/he";
import {
  ChartIcon,
  GlassIcon,
  InvoiceIcon,
  LogoutIcon,
  MenuIcon,
  MoreIcon,
  StockIcon,
  TagIcon,
  TruckIcon,
} from "./icons";

interface NavItem {
  to: string;
  label: string;
  icon: ComponentType<SVGProps<SVGSVGElement>>;
  /** Not for staff. */
  editorsOnly?: boolean;
}

const MAIN_ITEMS: NavItem[] = [
  { to: "/wines", label: he.nav.wines, icon: GlassIcon },
  { to: "/stock", label: he.nav.stock, icon: StockIcon },
  { to: "/menu", label: he.nav.menu, icon: MenuIcon },
  { to: "/invoices", label: he.nav.invoices, icon: InvoiceIcon, editorsOnly: true },
];
/** On a phone these sit under the "more" tab. */
const MORE_ITEMS: NavItem[] = [
  { to: "/suppliers", label: he.nav.suppliers, icon: TruckIcon },
  { to: "/sales", label: he.nav.sales, icon: ChartIcon, editorsOnly: true },
  { to: "/pricing", label: he.nav.pricing, icon: TagIcon, editorsOnly: true },
];
const PHONE_TABS: NavItem[] = [...MAIN_ITEMS, { to: "/more", label: he.nav.more, icon: MoreIcon }];

/**
 * Responsive shell. Desktop: side navigation on the start (right) side.
 * Phone: fixed bottom tab bar, sized for thumbs. Logical (start/end) utilities keep it RTL-correct.
 */
export function AppLayout() {
  const { data: me } = useMe();
  const logout = useLogout();
  const canEdit = useCanEdit();
  const allowed = (item: NavItem) => canEdit || !item.editorsOnly;

  return (
    <div className="min-h-dvh md:flex">
      <aside className="hidden md:flex md:w-60 md:shrink-0 md:flex-col md:border-e md:border-stone-200 md:bg-white">
        <div className="px-5 py-6">
          <div className="font-display text-lg font-bold text-brand-800">{he.appName}</div>
          {me && <div className="mt-1 text-sm text-stone-500">{me.restaurant.name}</div>}
        </div>
        <nav aria-label={he.appName} className="flex flex-1 flex-col gap-1 px-3">
          {[...MAIN_ITEMS, ...MORE_ITEMS].filter(allowed).map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-[15px] transition-colors ${
                  isActive
                    ? "bg-brand-50 font-medium text-brand-800"
                    : "text-stone-600 hover:bg-stone-100"
                }`
              }
            >
              <Icon className="size-5" />
              {label}
            </NavLink>
          ))}
        </nav>
        {me && (
          <div className="border-t border-stone-200 px-5 py-4 text-sm">
            <div className="truncate text-stone-700" dir="ltr">
              {me.email}
            </div>
            <div className="text-stone-500">{he.roles[me.role]}</div>
            <button
              type="button"
              onClick={() => logout.mutate()}
              className="mt-3 inline-flex items-center gap-2 text-stone-600 hover:text-brand-700"
            >
              <LogoutIcon className="size-4" />
              {he.auth.logout}
            </button>
          </div>
        )}
      </aside>

      {/* Phone header */}
      <header className="sticky top-0 z-10 flex items-center justify-between border-b border-stone-200 bg-white/95 px-4 py-3 backdrop-blur md:hidden">
        <div>
          <div className="font-display font-bold text-brand-800">{he.appName}</div>
          {me && <div className="text-xs text-stone-500">{me.restaurant.name}</div>}
        </div>
        <button
          type="button"
          onClick={() => logout.mutate()}
          aria-label={he.auth.logout}
          className="rounded-lg p-2 text-stone-600 active:bg-stone-100"
        >
          <LogoutIcon className="size-5" />
        </button>
      </header>

      <main className="flex-1 px-4 pt-4 pb-24 md:px-8 md:py-8">
        <Outlet />
      </main>

      {/* Phone bottom tabs */}
      <nav
        aria-label={he.appName}
        className="fixed inset-x-0 bottom-0 z-10 grid auto-cols-fr grid-flow-col border-t border-stone-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden"
      >
        {PHONE_TABS.filter(allowed).map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] ${
                isActive ? "text-brand-800" : "text-stone-500"
              }`
            }
          >
            <Icon className="size-5" />
            {label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

/** Phone "more" tab: links to the sections that don't fit in the bottom bar. */
export function MorePage() {
  const canEdit = useCanEdit();
  return (
    <div className="mx-auto max-w-4xl">
      <h1 className="mb-4 text-2xl font-bold text-brand-900">{he.nav.more}</h1>
      <ul className="divide-y divide-stone-200 rounded-xl border border-stone-200 bg-white">
        {MORE_ITEMS.filter((item) => canEdit || !item.editorsOnly).map(({ to, label, icon: Icon }) => (
          <li key={to}>
            <NavLink to={to} className="flex items-center gap-3 px-4 py-4 text-stone-800">
              <Icon className="size-5 text-brand-700" />
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
    </div>
  );
}
