import { Navigate, Route, Routes } from "react-router";
import { AppLayout, MorePage } from "./components/AppLayout";
import { RequireAuth } from "./components/RequireAuth";
import { CompetitorImportPage } from "./pages/CompetitorImportPage";
import { CompetitorsPage } from "./pages/CompetitorsPage";
import { InvoicePage } from "./pages/InvoicePage";
import { InvoicesPage } from "./pages/InvoicesPage";
import { LoginPage } from "./pages/LoginPage";
import { MenuOrderPage } from "./pages/MenuOrderPage";
import { MenuPage } from "./pages/MenuPage";
import { MenuWinesPage } from "./pages/MenuWinesPage";
import { NotFoundPage } from "./pages/PlaceholderPage";
import { PricingPage } from "./pages/PricingPage";
import { SalesEntryPage } from "./pages/SalesEntryPage";
import { SalesImportPage } from "./pages/SalesImportPage";
import { SalesPage } from "./pages/SalesPage";
import { StockCountPage } from "./pages/StockCountPage";
import { StockPage } from "./pages/StockPage";
import { SupplierFormPage, SuppliersPage } from "./pages/SuppliersPage";
import { WineFormPage } from "./pages/WineFormPage";
import { WinePricingPage } from "./pages/WinePricingPage";
import { WinesPage } from "./pages/WinesPage";

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <RequireAuth>
            <AppLayout />
          </RequireAuth>
        }
      >
        <Route index element={<Navigate to="/wines" replace />} />
        <Route path="/wines" element={<WinesPage />} />
        <Route path="/wines/new" element={<WineFormPage />} />
        <Route path="/wines/:id" element={<WineFormPage />} />
        <Route path="/stock" element={<StockPage />} />
        <Route path="/stock/count" element={<StockCountPage />} />
        {/* The page's old address, for bookmarks. */}
        <Route path="/sold-out" element={<Navigate to="/stock" replace />} />
        <Route path="/suppliers" element={<SuppliersPage />} />
        <Route path="/suppliers/new" element={<SupplierFormPage />} />
        <Route path="/suppliers/:id" element={<SupplierFormPage />} />
        <Route path="/more" element={<MorePage />} />
        <Route path="/menu" element={<MenuPage />} />
        <Route path="/menu/wines" element={<MenuWinesPage />} />
        <Route path="/menu/order" element={<MenuOrderPage />} />
        <Route path="/invoices" element={<InvoicesPage />} />
        <Route path="/invoices/:id" element={<InvoicePage />} />
        <Route path="/sales" element={<SalesPage />} />
        <Route path="/sales/new" element={<SalesEntryPage />} />
        <Route path="/sales/import" element={<SalesImportPage />} />
        <Route path="/pricing" element={<PricingPage />} />
        <Route path="/pricing/competitors" element={<CompetitorsPage />} />
        <Route path="/pricing/competitors/import" element={<CompetitorImportPage />} />
        <Route path="/pricing/:id" element={<WinePricingPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
