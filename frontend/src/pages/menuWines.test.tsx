import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "../App";
import type { Role, Wine } from "../api/types";
import { colorGroups } from "../lib/wines";
import { mockFetch, renderWithProviders } from "../test/utils";

const wine = (id: string, color: Wine["color"], country: string | null, onMenu: boolean | null): Wine => ({
  id,
  producer: "יקב",
  name: id,
  vintage: null,
  color,
  country,
  region: null,
  grapes: null,
  bottle_size_ml: 750,
  notes: null,
  listing:
    onMenu === null
      ? null
      : {
          id: `m-${id}`, section: "לבנים", bottle_price: "210.00", glass_price: null,
          display_order: 1, is_active: onMenu, sold_out: false, sold_out_at: null,
        },
});

let role: Role;
let wines: Wine[];
let sent: { url: string; body: unknown }[];

beforeEach(() => {
  role = "sommelier";
  sent = [];
  wines = [
    wine("אחד", "white", "צרפת", true),
    wine("שניים", "white", "ספרד", true),
    wine("שלוש", "white", null, null),
    wine("ארבע", "white", "צרפת", false),
    wine("חמש", "red", "ספרד", true),
  ];
  mockFetch((url, init) => {
    if (url === "/api/auth/me")
      return {
        status: 200,
        body: { id: "u", email: "a@example.com", full_name: null, role, restaurant: { id: "r", name: "בוב" } },
      };
    if (init?.method === "PUT") {
      const body = JSON.parse(String(init.body)) as { on_menu?: boolean };
      sent.push({ url: decodeURI(url), body });
      const id = decodeURI(url).split("/")[3];
      wines = wines.map((w) => (w.id === id ? wine(w.id, w.color, w.country, body.on_menu ?? true) : w));
      return { status: 200, body: wines.find((w) => w.id === id) };
    }
    if (url === "/api/wines") return { status: 200, body: wines };
    return { status: 404, body: { detail: "nope" } };
  });
});
afterEach(() => vi.unstubAllGlobals());

const open = (route: string) => {
  renderWithProviders(<App />, { route });
  return userEvent.setup();
};

it("groups by color, then country, with unknown countries last", () => {
  const groups = colorGroups([wine("x", "white", null, null), ...wines]);
  expect(groups.map((g) => [g.color, g.countries.map((c) => [c.country, c.wines.length])])).toEqual([
    ["white", [["צרפת", 2], ["ספרד", 1], [null, 2]]],
    ["red", [["ספרד", 1]]],
  ]);
});

it("keeps wines of a region together, counting a sub-region with the wider one", () => {
  const from = (id: string, region: string | null) => ({ ...wine(id, "white", "צרפת", true), region });
  const [white] = colorGroups([
    from("a", null), from("b", "סבואה"), from("c", "עמק הלואר"), from("d", "סבואה"), from("e", "שינו, עמק הלואר"),
  ]);
  expect(white!.countries[0]!.wines.map((w) => w.id).join("")).toBe("bdcea");
});

it("shows countries under the colors in the wine list", async () => {
  open("/wines");
  const white = within(await screen.findByRole("region", { name: "לבנים" }));
  expect(white.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
    "צרפת", "ספרד", "ללא מדינה",
  ]);
  const france = within(white.getByRole("region", { name: "צרפת" }));
  expect(france.getAllByRole("listitem")).toHaveLength(2);
});

it("takes a wine off the menu, with undo, and puts one back", async () => {
  const user = open("/menu/wines");
  await user.click(await screen.findByRole("button", { name: "הסרה מהתפריט: יקב אחד" }));
  expect(await screen.findByText("יקב אחד הוסר מהתפריט")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "ביטול הפעולה" }));
  await waitFor(() => expect(sent).toHaveLength(2));
  expect(sent).toEqual([
    { url: "/api/wines/אחד/on-menu", body: { on_menu: false } },
    { url: "/api/wines/אחד/on-menu", body: { on_menu: true } },
  ]);

  await user.click(screen.getByRole("radio", { name: /^לא בתפריט/ }));
  expect(screen.queryByText("חמש")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "הוספה לתפריט: יקב ארבע" }));
  expect(await screen.findByText("יקב ארבע נוסף לתפריט")).toBeInTheDocument();
  expect(sent[2]).toEqual({ url: "/api/wines/ארבע/on-menu", body: { on_menu: true } });
});

it("asks for a price when the wine has none", async () => {
  const user = open("/menu/wines");
  await user.click(await screen.findByRole("button", { name: "הוספה לתפריט: יקב שלוש" }));
  const form = within(screen.getByRole("form"));
  await user.click(form.getByRole("button", { name: "שמירה" }));
  expect(form.getByRole("alert")).toHaveTextContent("מחיר תקין");
  expect(sent).toEqual([]);
  await user.type(form.getByLabelText("מחיר בקבוק (₪)"), "180");
  await user.click(form.getByRole("button", { name: "שמירה" }));
  await waitFor(() =>
    expect(sent).toEqual([
      {
        url: "/api/wines/שלוש/listing",
        body: { section: "לבנים", bottle_price: "180", glass_price: null, is_active: true },
      },
    ]),
  );
  expect(await screen.findByRole("button", { name: "הסרה מהתפריט: יקב שלוש" })).toBeInTheDocument();
});

it("is only for menu editors", async () => {
  role = "staff";
  open("/menu/wines");
  expect(await screen.findByRole("heading", { name: "תפריט היין" })).toBeInTheDocument();
});
