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
