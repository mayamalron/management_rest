import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api } from "./client";
import type {
  GeneratedMenu,
  Me,
  Menu,
  MenuSection,
  MenuSettings,
  PricePoint,
  Supplier,
  SupplierInput,
  Wine,
  WineInput,
} from "./types";

export const queryKeys = {
  me: ["me"] as const,
  wines: ["wines"] as const,
  prices: (wineId: string) => ["wines", wineId, "prices"] as const,
  suppliers: ["suppliers"] as const,
  menu: ["menu"] as const,
  menuPreview: ["menu", "preview"] as const,
};

/** Current user, or null when not logged in. */
export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: async () => {
      try {
        return await api<Me>("/auth/me");
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
    staleTime: 5 * 60_000,
    retry: false,
  });
}

export function useLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      api<Me>("/auth/login", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: (me) => {
      qc.clear();
      qc.setQueryData(queryKeys.me, me);
    },
  });
}

export function useLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<void>("/auth/logout", { method: "POST" }),
    onSettled: () => {
      qc.clear();
      qc.setQueryData(queryKeys.me, null);
    },
  });
}

export function useWines() {
  return useQuery({ queryKey: queryKeys.wines, queryFn: () => api<Wine[]>("/wines") });
}

/** May the user change wines, prices and suppliers? Staff may only mark wines sold out. */
export function useCanEdit(): boolean {
  const { data: me } = useMe();
  return me?.role === "owner" || me?.role === "sommelier";
}

export function usePriceHistory(wineId: string) {
  return useQuery({
    queryKey: queryKeys.prices(wineId),
    queryFn: () => api<PricePoint[]>(`/wines/${wineId}/price-history`),
  });
}

export function useSaveWine(id?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: WineInput) =>
      api<Wine>(id ? `/wines/${id}` : "/wines", {
        method: id ? "PUT" : "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.wines }),
  });
}

/** Archive a wine, or bring an archived one back. */
export function useArchiveWine() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, archive }: { id: string; archive: boolean }) =>
      archive
        ? api<unknown>(`/wines/${id}`, { method: "DELETE" })
        : api<unknown>(`/wines/${id}/restore`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.wines }),
  });
}

interface SoldOutChange {
  listingIds: string[];
  soldOut: boolean;
  /** YYYY-MM-DD in Israel; omit for now. */
  on?: string;
}

/** Marks listings sold out or available. The list updates at once and rolls back on failure. */
export function useSetSoldOut() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ listingIds, soldOut, on }: SoldOutChange) =>
      api<{ changed_ids: string[] }>(soldOut ? "/listings/sold-out" : "/listings/available", {
        method: "POST",
        body: JSON.stringify(
          soldOut ? { listing_ids: listingIds, sold_out_on: on ?? null } : { listing_ids: listingIds },
        ),
      }),
    onMutate: async ({ listingIds, soldOut, on }) => {
      await qc.cancelQueries({ queryKey: queryKeys.wines, exact: true });
      const previous = qc.getQueryData<Wine[]>(queryKeys.wines);
      const at = soldOut ? (on ? `${on}T12:00:00Z` : new Date().toISOString()) : null;
      const ids = new Set(listingIds);
      qc.setQueryData<Wine[]>(queryKeys.wines, (wines) =>
        wines?.map((w) =>
          w.listing && ids.has(w.listing.id) && w.listing.sold_out !== soldOut
            ? { ...w, listing: { ...w.listing, sold_out: soldOut, sold_out_at: at } }
            : w,
        ),
      );
      return { previous };
    },
    onError: (_e, _v, ctx) => qc.setQueryData(queryKeys.wines, ctx?.previous),
    onSettled: () => qc.invalidateQueries({ queryKey: queryKeys.wines, exact: true }),
  });
}

export function useSuppliers() {
  return useQuery({ queryKey: queryKeys.suppliers, queryFn: () => api<Supplier[]>("/suppliers") });
}

export function useSaveSupplier(id?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: SupplierInput) =>
      api<Supplier>(id ? `/suppliers/${id}` : "/suppliers", {
        method: id ? "PUT" : "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.suppliers }),
  });
}

export function useDeleteSupplier() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/suppliers/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.suppliers }),
  });
}

// The menu depends on every wine, so it is always reloaded when shown (staleTime 0).
export function useMenu() {
  return useQuery({ queryKey: queryKeys.menu, queryFn: () => api<Menu>("/menu"), staleTime: 0 });
}

/** The menu as a self-contained HTML document. */
export function useMenuPreview() {
  return useQuery({
    queryKey: queryKeys.menuPreview,
    queryFn: () => api<string>("/menu/preview"),
    staleTime: 0,
  });
}

function useMenuMutation<In, Out>(send: (input: In) => Promise<Out>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSettled: () => qc.invalidateQueries({ queryKey: queryKeys.menu }),
  });
}

export function useSaveMenuSettings() {
  return useMenuMutation((body: MenuSettings) =>
    api<MenuSettings>("/menu/settings", { method: "PUT", body: JSON.stringify(body) }),
  );
}

export function useSaveMenuOrder() {
  const qc = useQueryClient();
  return useMenuMutation(async (sections: MenuSection[]) => {
    await api<void>("/menu/order", {
      method: "PUT",
      body: JSON.stringify({
        sections: sections.map((s) => ({
          name: s.name,
          by_country: s.by_country,
          listing_ids: s.wines.map((w) => w.listing_id),
        })),
      }),
    });
    void qc.invalidateQueries({ queryKey: queryKeys.wines, exact: true });
  });
}

export function useGenerateMenu() {
  return useMenuMutation<void, GeneratedMenu>(() => api<GeneratedMenu>("/menu/pdfs", { method: "POST" }));
}

export const menuFileUrl = (id: string) => `/api/menu/pdfs/${id}/file`;
