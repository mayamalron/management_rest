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
