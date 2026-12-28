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
  is_active: boolean;
  sold_out: boolean;
}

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
  listings: Listing[];
}
