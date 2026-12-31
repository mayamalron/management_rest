export type Role = "owner" | "sommelier" | "staff";

export type WineColor =
  | "sparkling"
  | "white"
  | "rose"
  | "orange"
  | "red"
  | "dessert"
  | "fortified";

/** Display / menu order of wine colors. */
export const COLOR_ORDER: WineColor[] = [
  "sparkling",
  "white",
  "rose",
  "orange",
  "red",
  "dessert",
  "fortified",
];

export interface Me {
  id: string;
  email: string;
  full_name: string | null;
  role: Role;
  restaurant: { id: string; name: string };
}

/** Money fields are decimal strings (e.g. "250.00"), never JS numbers. */
export interface Listing {
  id: string;
  section: string;
  bottle_price: string;
  glass_price: string | null;
  display_order: number;
  is_active: boolean;
  sold_out: boolean;
  sold_out_at: string | null;
}

export interface PricePoint {
  id: string;
  bottle_price: string;
  glass_price: string | null;
  changed_at: string;
}

export interface Supplier {
  id: string;
  name: string;
  contact_name: string | null;
  phone: string | null;
  email: string | null;
  notes: string | null;
}

export type SupplierInput = Omit<Supplier, "id">;

export interface Wine {
  id: string;
  producer: string;
  name: string;
  vintage: number | null;
  color: WineColor;
  country: string | null;
  region: string | null;
  grapes: string | null;
  bottle_size_ml: number;
  notes: string | null;
  /** The wine's place on the menu; null if it was never on it. */
  listing: Listing | null;
}

export type PageFormat = "booklet_a5" | "booklet_a4" | "a4" | "custom";

export interface MenuSettings {
  title: string;
  page_format: PageFormat;
  /** Set only for the custom format. */
  width_mm: number | null;
  height_mm: number | null;
}

export interface MenuWine {
  listing_id: string;
  producer: string;
  name: string;
  vintage: number | null;
  country: string | null;
  sold_out: boolean;
}

export interface MenuSection {
  name: string;
  by_country: boolean;
  /** In menu order; grouped by country when by_country is on. */
  wines: MenuWine[];
}

export interface GeneratedMenu {
  id: string;
  created_at: string;
  created_by: string | null;
  page_format: PageFormat;
  page_count: number;
  wine_count: number;
}

export interface Menu {
  settings: MenuSettings;
  sections: MenuSection[];
  /** Newest first. */
  history: GeneratedMenu[];
  /** The newest PDF matches the menu as it is now. */
  up_to_date: boolean;
}

export interface WineInput {
  producer: string;
  name: string;
  vintage: number | null;
  color: WineColor;
  country: string;
  region: string;
  grapes: string;
  bottle_size_ml: number;
  notes: string;
  /** null leaves the current listing unchanged. */
  listing: Pick<Listing, "section" | "bottle_price" | "glass_price" | "is_active"> | null;
}

export type InvoiceStatus = "uploaded" | "extracted" | "reviewed" | "confirmed" | "failed";
export type LineAction = "match" | "create" | "skip";

/** Wine details read from an invoice; any of them may be missing. */
export interface WineDraft {
  producer: string | null;
  name: string | null;
  vintage: number | null;
  color: WineColor | null;
  country: string | null;
  region: string | null;
  grapes: string | null;
  bottle_size_ml: number | null;
}

export interface InvoiceLine {
  id: string;
  raw_text: string;
  action: LineAction;
  quantity: number | null;
  /** As printed; see net_unit_cost for the cost before VAT. */
  unit_cost: string | null;
  line_total: string | null;
  matched_wine_id: string | null;
  /** "0.000" to "1.000" */
  match_confidence: string | null;
  wine: WineDraft;
  /** Names of fields the AI was not sure about. */
  uncertain: string[];
  net_unit_cost: string | null;
  last_cost: string | null;
  adds_up: boolean;
}

export interface InvoiceListItem {
  id: string;
  status: InvoiceStatus;
  /** The AI is reading it right now. */
  reading: boolean;
  error: string | null;
  document_type: string;
  supplier: string | null;
  invoice_number: string | null;
  /** YYYY-MM-DD */
  invoice_date: string | null;
  total_amount: string | null;
  filename: string | null;
  /** Who sent it, if it came by email. */
  email_from: string | null;
  created_at: string;
}

/** An email to the invoice mailbox that needs a person: no invoice in it, or a bad file. */
export interface InvoiceMail {
  id: string;
  sender: string;
  subject: string;
  sent_at: string;
  invoice_count: number;
  problems: { filename: string | null; code: string }[];
}

export interface InvoiceMailbox {
  /** null when no mailbox is set up */
  address: string | null;
  checked_at: string | null;
  error: string | null;
  attention: InvoiceMail[];
}

/** After confirming: a wine to add to the menu, or a sold-out one that is back. */
export interface FollowUp {
  wine_id: string;
  listing_id: string | null;
  suggested_price: string | null;
}

export interface Invoice extends InvoiceListItem {
  page_count: number;
  supplier_id: string | null;
  supplier_name: string | null;
  prices_include_vat: boolean | null;
  vat_rate: string | null;
  subtotal_amount: string | null;
  vat_amount: string | null;
  lines: InvoiceLine[];
  warnings: string[];
  summary: { bottles: number; new_wines: number; net_total: string };
  follow_ups: FollowUp[];
}

export interface InvoiceLineInput
  extends Pick<
    InvoiceLine,
    "raw_text" | "action" | "quantity" | "unit_cost" | "line_total" | "matched_wine_id" | "wine"
  > {
  /** null adds a line. */
  id: string | null;
}

export interface InvoiceInput
  extends Pick<
    Invoice,
    | "supplier_id"
    | "supplier_name"
    | "invoice_number"
    | "invoice_date"
    | "prices_include_vat"
    | "vat_rate"
    | "subtotal_amount"
    | "vat_amount"
    | "total_amount"
  > {
  lines: InvoiceLineInput[];
}

export type ServingUnit = "bottle" | "glass";

export interface SalesInput {
  /** YYYY-MM-DD */
  sold_on: string;
  /** unit_price null = the menu price */
  lines: { wine_id: string; unit: ServingUnit; quantity: number; unit_price: string | null }[];
}

export interface WineFigures {
  wine_id: string;
  name: string;
  bottles: string;
  glasses: string;
  revenue: string;
  last_sold_on: string | null;
  slow: boolean;
  /** null = never counted or received */
  stock: string | null;
  counted_on: string | null;
  days_left: number | null;
  unit_cost: string | null;
  stock_value: string | null;
}

export interface Dashboard {
  days: number;
  /** Set when sales were first recorded after the period began. */
  data_from: string | null;
  revenue: string;
  bottles: string;
  glasses: string;
  stock_bottles: string;
  stock_value: string;
  without_cost: number;
  uncounted: number;
  wines: WineFigures[];
}

export interface SaleBatch {
  id: string;
  source: "manual" | "pos_import";
  recorded_at: string;
  created_by: string | null;
  filename: string | null;
  first_day: string;
  last_day: string;
  bottles: string;
  glasses: string;
  total: string;
}

export type SalesColumn = "item" | "quantity" | "date" | "unit_price" | "total";
/** Column index in the file, or null. */
export type ColumnMapping = Record<SalesColumn, number | null>;

export interface FileColumns {
  header: string[];
  sample: string[][];
  row_count: number;
  mapping: ColumnMapping;
  remembered: boolean;
}

export interface ImportItem {
  key: string;
  name: string;
  quantity: string;
  total: string | null;
  wine_id: string | null;
  unit: ServingUnit;
  remembered: boolean;
  sure: boolean;
}

export interface ImportCheck {
  items: ImportItem[];
  row_count: number;
  problems: { line: number; code: string }[];
  problem_count: number;
  first_day: string | null;
  last_day: string | null;
  already_imported: number;
}

export interface ImportOptions {
  mapping: ColumnMapping;
  sold_on: string | null;
  choices?: Pick<ImportItem, "key" | "wine_id" | "unit">[];
}

export interface StockLevel {
  wine_id: string;
  bottles: string;
  counted_on: string | null;
}

export interface StockMovement {
  id: string;
  movement_type: "received" | "sold" | "adjustment" | "breakage";
  quantity_delta: string;
  moved_at: string;
  reference: string | null;
}

export type PriceRounding = "nearest_1" | "nearest_5" | "nearest_10" | "ending_9";
export type PriceFlag = "low_margin" | "cost_up" | "above_market" | "below_market";

export interface PricingSettings {
  target_margin_percent: string;
  competitor_gap_percent: number;
  rounding: PriceRounding;
}

/** Prices include VAT; costs don't. */
export interface UnitFigures {
  price: string | null;
  cost: string | null;
  markup: string | null;
  margin_percent: string | null;
  cost_when_priced: string | null;
  competitor_median: string | null;
  competitor_count: number;
  competitor_gap_percent: string | null;
  flags: PriceFlag[];
}

export type WinePricing = {
  wine_id: string;
  unit_cost: string | null;
  cost_date: string | null;
} & Record<ServingUnit, UnitFigures>;

export interface PricingOverview {
  settings: PricingSettings;
  vat_percent: string;
  glasses_per_bottle: string;
  wines: WinePricing[];
}

export interface PriceOption {
  kind: "keep" | "target" | "middle" | "market";
  price: string;
  markup: string | null;
  margin_percent: string | null;
}

export interface PriceSuggestion {
  price: string;
  explanation: string;
  created_at: string;
  outdated: boolean;
}

export type WinePricingDetails = {
  figures: WinePricing;
  costs: { id: string; unit_cost: string; cost_date: string; supplier: string | null }[];
  ai_available: boolean;
} & Record<ServingUnit, { options: PriceOption[]; suggestion: PriceSuggestion | null }>;

export interface CompetitorPriceInput {
  competitor_name: string;
  wine_id: string | null;
  /** The wine's name as the other restaurant writes it. */
  wine_text: string | null;
  price: string;
  unit: ServingUnit;
  /** YYYY-MM-DD */
  observed_on: string;
  source: string | null;
}

export type CompetitorPrice = CompetitorPriceInput & { id: string };

export type CompetitorColumn = "competitor" | "wine" | "price" | "unit" | "date" | "source";
export type CompetitorMapping = Record<CompetitorColumn, number | null>;

export interface CompetitorFileColumns {
  header: string[];
  sample: string[][];
  row_count: number;
  mapping: CompetitorMapping;
}

export interface CompetitorItem {
  key: string;
  name: string;
  count: number;
  wine_id: string | null;
  sure: boolean;
}

export interface CompetitorCheck {
  items: CompetitorItem[];
  row_count: number;
  problems: { line: number; code: string }[];
  problem_count: number;
}

export interface CompetitorImportOptions {
  mapping: CompetitorMapping;
  competitor_name: string | null;
  observed_on: string | null;
  choices?: Pick<CompetitorItem, "key" | "wine_id">[];
}
