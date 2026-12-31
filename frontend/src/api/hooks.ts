import { useMutation, useMutationState, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api } from "./client";
import type {
  CompetitorCheck,
  CompetitorFileColumns,
  CompetitorImportOptions,
  CompetitorPrice,
  CompetitorPriceInput,
  Dashboard,
  FileColumns,
  GeneratedMenu,
  Invoice,
  InvoiceInput,
  ImportCheck,
  ImportOptions,
  InvoiceListItem,
  InvoiceMailbox,
  Me,
  Menu,
  MenuSection,
  MenuSettings,
  PricePoint,
  PricingOverview,
  PricingSettings,
  SaleBatch,
  SalesInput,
  ServingUnit,
  StockLevel,
  StockMovement,
  Supplier,
  SupplierInput,
  Wine,
  WineInput,
  WinePricingDetails,
} from "./types";

export const queryKeys = {
  me: ["me"] as const,
  wines: ["wines"] as const,
  prices: (wineId: string) => ["wines", wineId, "prices"] as const,
  suppliers: ["suppliers"] as const,
  menu: ["menu"] as const,
  menuPreview: ["menu", "preview"] as const,
  invoices: ["invoices"] as const,
  invoiceMailbox: ["invoice-mailbox"] as const,
  sales: ["sales"] as const,
  stock: ["sales", "stock"] as const,
  pricing: ["pricing"] as const,
  winePricing: (wineId: string) => ["pricing", wineId] as const,
  competitors: ["pricing", "competitors"] as const,
  invoice: (id: string) => ["invoices", id] as const,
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

/** Take a wine off the menu, or put it on. A wine that was never on it needs a listing. */
export function useSetOnMenu(wineId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (change: { onMenu: boolean } | { listing: NonNullable<WineInput["listing"]> }) =>
      "listing" in change
        ? api<Wine>(`/wines/${wineId}/listing`, {
            method: "PUT",
            body: JSON.stringify(change.listing),
          })
        : api<Wine>(`/wines/${wineId}/on-menu`, {
            method: "PUT",
            body: JSON.stringify({ on_menu: change.onMenu }),
          }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.menu });
      return qc.invalidateQueries({ queryKey: queryKeys.wines, exact: true });
    },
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

export function useInvoices() {
  return useQuery({
    queryKey: queryKeys.invoices,
    queryFn: () => api<InvoiceListItem[]>("/invoices"),
    staleTime: 0,
    refetchInterval: (q) => (q.state.data?.some((i) => i.reading) ? 4000 : 60_000), // new ones come by email,
  });
}

export function useInvoiceMailbox() {
  return useQuery({
    queryKey: queryKeys.invoiceMailbox,
    queryFn: () => api<InvoiceMailbox>("/invoice-mailbox"),
    refetchInterval: 60_000,
  });
}

export function useMailHandled() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      api<void>(`/invoice-mailbox/messages/${id}/handled`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.invoiceMailbox }),
  });
}

export function useInvoice(id: string) {
  return useQuery({
    queryKey: queryKeys.invoice(id),
    queryFn: () => api<Invoice>(`/invoices/${id}`),
    staleTime: 0,
    refetchInterval: (q) => (q.state.data?.reading ? 4000 : false),
  });
}

export const invoicePageUrl = (id: string, page: number) => `/api/invoices/${id}/pages/${page}`;

function useInvoiceMutation<In>(send: (input: In) => Promise<Invoice>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSuccess: (invoice) => {
      qc.setQueryData(queryKeys.invoice(invoice.id), invoice);
      void qc.invalidateQueries({ queryKey: queryKeys.invoices, exact: true });
    },
  });
}

export function useUploadInvoice() {
  return useInvoiceMutation((file: File) => {
    const body = new FormData();
    body.append("file", file);
    return api<Invoice>("/invoices", { method: "POST", body });
  });
}

const READ_INVOICE = "read-invoice";

/** Has the AI read the invoice. Takes a while: any screen can follow it with useReadState. */
export function useReadInvoice() {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: [READ_INVOICE],
    mutationFn: (id: string) => api<Invoice>(`/invoices/${id}/read`, { method: "POST" }),
    onSuccess: (invoice) => qc.setQueryData(queryKeys.invoice(invoice.id), invoice),
    onSettled: () => qc.invalidateQueries({ queryKey: queryKeys.invoices }),
  });
}

export function useReadState(id: string): { pending: boolean; error: unknown } {
  const last = useMutationState({
    filters: { mutationKey: [READ_INVOICE], predicate: (m) => m.state.variables === id },
    select: (m) => ({ pending: m.state.status === "pending", error: m.state.error as unknown }),
  }).at(-1);
  return last ?? { pending: false, error: null };
}

export function useSaveInvoice(id: string) {
  return useInvoiceMutation((body: InvoiceInput) =>
    api<Invoice>(`/invoices/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  );
}

export function useConfirmInvoice(id: string) {
  const qc = useQueryClient();
  return useInvoiceMutation<void>(async () => {
    const invoice = await api<Invoice>(`/invoices/${id}/confirm`, { method: "POST" });
    // It may have created wines and a supplier.
    void qc.invalidateQueries({ queryKey: queryKeys.suppliers });
    void qc.invalidateQueries({ queryKey: queryKeys.sales });
    await qc.invalidateQueries({ queryKey: queryKeys.wines });
    return invoice;
  });
}

export function useDeleteInvoice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/invoices/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.invoices, exact: true }),
  });
}

export function useDashboard(days: number, enabled = true) {
  return useQuery({
    enabled,
    queryKey: [...queryKeys.sales, "dashboard", days],
    queryFn: () => api<Dashboard>(`/sales/dashboard?days=${days}`),
    placeholderData: (previous) => previous,
    staleTime: 0,
  });
}

export function useSaleBatches() {
  return useQuery({
    queryKey: [...queryKeys.sales, "batches"],
    queryFn: () => api<SaleBatch[]>("/sales/batches"),
    staleTime: 0,
  });
}

/** Bottles per wine id. A wine that is missing was never counted or received. */
export function useStock() {
  return useQuery({
    queryKey: [...queryKeys.stock, "levels"],
    queryFn: () => api<StockLevel[]>("/stock"),
    select: (levels) => new Map(levels.map((l) => [l.wine_id, l])),
    staleTime: 0,
  });
}

export function useStockMovements(wineId: string) {
  return useQuery({
    queryKey: [...queryKeys.stock, wineId],
    queryFn: () => api<StockMovement[]>(`/stock/${wineId}/movements`),
    staleTime: 0,
  });
}

/** Every change to sales or stock changes the whole dashboard. */
function useSalesMutation<In, Out>(send: (input: In) => Promise<Out>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.sales }),
  });
}

const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export const useAddSales = () =>
  useSalesMutation((body: SalesInput) => api<SaleBatch>("/sales", post(body)));

export const useDeleteBatch = () =>
  useSalesMutation((id: string) => api<void>(`/sales/batches/${id}`, { method: "DELETE" }));

export const useCountStock = () =>
  useSalesMutation((lines: { wine_id: string; bottles: string }[]) =>
    api<void>("/stock/count", post({ lines })),
  );

export const useRecordBreakage = () =>
  useSalesMutation((body: { wine_id: string; bottles: string; note: string }) =>
    api<void>("/stock/breakage", post(body)),
  );

function importForm(file: File, options?: ImportOptions | CompetitorImportOptions): RequestInit {
  const body = new FormData();
  body.append("file", file);
  if (options) body.append("options", JSON.stringify(options));
  return { method: "POST", body };
}

/** The import sends the file with every step; the server keeps nothing until the last one. */
export const useImportColumns = () =>
  useMutation({ mutationFn: (file: File) => api<FileColumns>("/sales/import/columns", importForm(file)) });

interface ImportStep {
  file: File;
  options: ImportOptions;
}

export const useImportCheck = () =>
  useMutation({
    mutationFn: ({ file, options }: ImportStep) =>
      api<ImportCheck>("/sales/import/check", importForm(file, options)),
  });

export const useImportSales = () =>
  useSalesMutation(({ file, options }: ImportStep) =>
    api<SaleBatch>("/sales/import", importForm(file, options)),
  );

// Prices, costs and other restaurants' prices all change the same figures, so always refetch.
export function usePricing() {
  return useQuery({
    queryKey: queryKeys.pricing,
    queryFn: () => api<PricingOverview>("/pricing"),
    staleTime: 0,
  });
}

export function useWinePricing(wineId: string) {
  return useQuery({
    queryKey: queryKeys.winePricing(wineId),
    queryFn: () => api<WinePricingDetails>(`/pricing/wines/${wineId}`),
    staleTime: 0,
  });
}

function usePricingMutation<In, Out>(send: (input: In) => Promise<Out>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.pricing }),
  });
}

export const useSavePricingSettings = () =>
  usePricingMutation((body: PricingSettings) =>
    api<PricingSettings>("/pricing/settings", { method: "PUT", body: JSON.stringify(body) }),
  );

export function useAddCost() {
  const qc = useQueryClient();
  return usePricingMutation(async ({ wineId, cost }: { wineId: string; cost: string }) => {
    const result = await api<WinePricingDetails>(
      `/pricing/wines/${wineId}/costs`,
      post({ unit_cost: cost }),
    );
    void qc.invalidateQueries({ queryKey: queryKeys.sales }); // the stock's value
    return result;
  });
}

/** The AI's advice. It is only shown: applying a price is a separate step. */
export const useSuggestPrice = (wineId: string) =>
  usePricingMutation((unit: ServingUnit) =>
    api<WinePricingDetails>(`/pricing/wines/${wineId}/suggest`, post({ unit })),
  );

export function useSetPrice(wineId: string) {
  const qc = useQueryClient();
  return usePricingMutation(async (listing: NonNullable<WineInput["listing"]>) => {
    const wine = await api<Wine>(`/wines/${wineId}/listing`, {
      method: "PUT",
      body: JSON.stringify(listing),
    });
    void qc.invalidateQueries({ queryKey: queryKeys.menu });
    await qc.invalidateQueries({ queryKey: queryKeys.wines });
    return wine;
  });
}

export function useCompetitorPrices() {
  return useQuery({
    queryKey: queryKeys.competitors,
    queryFn: () => api<CompetitorPrice[]>("/competitor-prices"),
    staleTime: 0,
  });
}

/** With an id it changes that price, without one it adds a price. */
export const useSaveCompetitorPrice = () =>
  usePricingMutation(({ id, ...body }: CompetitorPriceInput & { id?: string }) =>
    api<CompetitorPrice>(id ? `/competitor-prices/${id}` : "/competitor-prices", {
      method: id ? "PUT" : "POST",
      body: JSON.stringify(body),
    }),
  );

export const useDeleteCompetitorPrice = () =>
  usePricingMutation((id: string) => api<void>(`/competitor-prices/${id}`, { method: "DELETE" }));

export const useCompetitorColumns = () =>
  useMutation({
    mutationFn: (file: File) =>
      api<CompetitorFileColumns>("/competitor-prices/import/columns", importForm(file)),
  });

interface CompetitorStep {
  file: File;
  options: CompetitorImportOptions;
}

export const useCompetitorCheck = () =>
  useMutation({
    mutationFn: ({ file, options }: CompetitorStep) =>
      api<CompetitorCheck>("/competitor-prices/import/check", importForm(file, options)),
  });

export const useImportCompetitors = () =>
  usePricingMutation(({ file, options }: CompetitorStep) =>
    api<{ added: number; already_there: number }>(
      "/competitor-prices/import",
      importForm(file, options),
    ),
  );
