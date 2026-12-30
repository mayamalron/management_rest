import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import type { Dashboard, ImportCheck, Role, SaleBatch, Wine, WineFigures } from "../api/types";
import { formatQuantity } from "../lib/format";
import { mockFetch, renderWithProviders } from "../test/utils";

const wine = (id: string, name: string, color: Wine["color"] = "white"): Wine => ({
  id,
  producer: "יקב",
  name,
  vintage: null,
  color,
  country: null,
  region: null,
  grapes: null,
  bottle_size_ml: 750,
  notes: null,
  listing: {
    id: `m-${id}`, section: "לבנים", bottle_price: "210.00", glass_price: "52.00",
    display_order: 1, is_active: true, sold_out: false, sold_out_at: null,
  },
});

const figures = (wine_id: string, changes: Partial<WineFigures> = {}): WineFigures => ({
  wine_id,
  name: wine_id,
  bottles: "0",
  glasses: "0",
  revenue: "0",
  last_sold_on: null,
  slow: false,
  stock: null,
  counted_on: null,
  days_left: null,
  unit_cost: null,
  stock_value: null,
  ...changes,
});

const batch: SaleBatch = {
  id: "b1", source: "pos_import", recorded_at: "2026-12-04T10:00:00Z", created_by: null,
  filename: "pos.csv", first_day: "2026-12-01", last_day: "2026-12-03", bottles: "2.000",
  glasses: "5.000", total: "660.00",
};

const check: ImportCheck = {
  items: [
    { key: "colin", name: "קולאן", quantity: "2.000", total: "420.00", wine_id: "w1", unit: "bottle", remembered: true, sure: true },
    { key: "blanc", name: "כוס בלאן", quantity: "5.000", total: null, wine_id: "w2", unit: "glass", remembered: false, sure: false },
    { key: "bread", name: "לחם", quantity: "8.000", total: "192.00", wine_id: null, unit: "bottle", remembered: false, sure: false },
  ],
  row_count: 4,
  problems: [{ line: 9, code: "bad_date" }],
  problem_count: 1,
  first_day: "2026-12-01",
  last_day: "2026-12-03",
  already_imported: 3,
};

let role: Role;
let dashboard: Dashboard;
let sent: { method: string; url: string; body: unknown }[];

beforeEach(() => {
  role = "sommelier";
  sent = [];
  localStorage.clear();
  dashboard = {
    days: 30, data_from: "2026-12-10", revenue: "1890.00", bottles: "9.000", glasses: "5.000",
    stock_bottles: "10.000", stock_value: "620.00", without_cost: 0, uncounted: 1,
    wines: [
      figures("w1", { bottles: "9.000", glasses: "5.000", revenue: "1890.00", last_sold_on: "2026-12-20", stock: "10.000", days_left: 5, stock_value: "620.00" }),
      figures("w2", { slow: true, stock: "0.000" }),
      figures("w3", { slow: true }),
      figures("gone", { name: "יין בארכיון", bottles: "1.000", revenue: "2000.00" }),
    ],
  };
  mockFetch((url, init) => {
    const method = init?.method ?? "GET";
    if (method !== "GET") {
      const raw = init?.body;
      const form = raw instanceof FormData ? raw.get("options") : raw;
      sent.push({ method, url, body: typeof form === "string" ? JSON.parse(form) : null });
    }
    if (url === "/api/auth/me")
      return {
        status: 200,
        body: { id: "u", email: "a@example.com", full_name: null, role, restaurant: { id: "r", name: "בוב" } },
      };
    if (url === "/api/wines")
      return { status: 200, body: [wine("w1", "קולאן"), wine("w2", "בלאן"), wine("w3", "רוז", "red")] };
    if (url.startsWith("/api/sales/dashboard")) return { status: 200, body: dashboard };
    if (url === "/api/stock")
      return {
        status: 200,
        body: [
          { wine_id: "w1", bottles: "10.000", counted_on: "2026-12-20" },
          { wine_id: "w2", bottles: "0.000", counted_on: null },
        ],
      };
    if (url === "/api/sales/batches") return { status: 200, body: [batch] };
    if (url === "/api/sales/import/columns")
      return {
        status: 200,
        body: {
          header: ["תאריך", "פריט", "כמות"], sample: [["01/12/2026", "קולאן", "2"]], row_count: 4,
          mapping: { item: 1, quantity: null, date: 0, unit_price: null, total: null }, remembered: false,
        },
      };
    if (url === "/api/sales/import/check") return { status: 200, body: check };
    if (url.endsWith("/movements"))
      return {
        status: 200,
        body: [{ id: "m", movement_type: "received", quantity_delta: "12.000", moved_at: "2026-12-01T10:00:00Z", reference: "חשבונית 7" }],
      };
    if (url === "/api/sales" || url === "/api/sales/import") return { status: 201, body: batch };
    if (url.startsWith("/api/listings")) return { status: 200, body: { changed_ids: [] } };
    return { status: 204 };
  });
});
afterEach(() => vi.unstubAllGlobals());

const open = (route: string) => {
  renderWithProviders(<App />, { route });
  return userEvent.setup();
};

it("formats quantities", () => {
  expect(["5.000", "4.500", "10", "10.00", "-0.200"].map(formatQuantity)).toEqual(["5", "4.5", "10", "10", "-0.2"]);
});

describe("dashboard", () => {
  it("shows best sellers first, including archived wines", async () => {
    open("/sales");
    const archived = await screen.findByText("יין בארכיון");
    const rows = archived.closest("ul")!.querySelectorAll("li");
    expect(rows[0]).toHaveTextContent("יין בארכיון");
    expect(rows[1]).toHaveTextContent(/קולאן ?9 בקבוקים · 5 כוסות₪1,890/);
    expect(screen.getByText(/רק מ-10\/12\/2026/)).toBeInTheDocument();
  });

  it("lists slow movers", async () => {
    const user = open("/sales");
    await user.click(await screen.findByRole("radio", { name: "לא זזים" }));
    expect(screen.getAllByText("אין מכירה רשומה")).toHaveLength(2);
  });

  it("deletes recorded sales only after a second press", async () => {
    const user = open("/sales");
    await user.click(await screen.findByRole("button", { name: "מחיקה" }));
    expect(sent).toEqual([]);
    await user.click(screen.getByRole("button", { name: "ללחוץ שוב למחיקה" }));
    await waitFor(() => expect(sent[0]).toMatchObject({ method: "DELETE", url: "/api/sales/batches/b1" }));
  });

  it("is not for staff", async () => {
    role = "staff";
    open("/sales");
    expect(await screen.findByRole("heading", { name: "יינות" })).toBeInTheDocument();
  });
});

describe("sales entry", () => {
  it("records several wines, at the menu price unless changed", async () => {
    const user = open("/sales/new");
    for (const name of ["קולאן", "בלאן"]) {
      await user.type(await screen.findByLabelText("הוספת יין"), name);
      await user.click(screen.getByRole("button", { name: new RegExp(name) }));
    }
    const first = within(screen.getByRole("listitem", { name: "יקב קולאן" }));
    await user.click(first.getByRole("radio", { name: "כוס" }));
    expect(first.getByLabelText(/מחיר ליחידה/)).toHaveValue("52");
    const second = within(screen.getByRole("listitem", { name: "יקב בלאן" }));
    await user.clear(second.getByLabelText("כמות"));
    await user.click(screen.getByRole("button", { name: "שמירת המכירות" }));
    expect(second.getByRole("alert")).toHaveTextContent("מספר שלם");
    expect(sent).toEqual([]);
    await user.type(second.getByLabelText("כמות"), "3");
    await user.clear(second.getByLabelText(/מחיר ליחידה/));
    await user.type(second.getByLabelText(/מחיר ליחידה/), "200");
    await user.click(screen.getByRole("button", { name: "שמירת המכירות" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect((sent[0]!.body as { lines: unknown }).lines).toEqual([
      { wine_id: "w2", unit: "bottle", quantity: 3, unit_price: "200" },
      { wine_id: "w1", unit: "glass", quantity: 1, unit_price: null },
    ]);
  });
});

describe("stock", () => {
  it("shows how many bottles there are, and updates one wine", async () => {
    const user = open("/stock");
    expect(await screen.findByText(/ליין אחד בתפריט עוד לא נרשמה כמות/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "עדכון כמות: יקב רוז (לא נספר)" })).toBeInTheDocument();
    expect(await screen.findByText("נשאר ל-5 ימים")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "עדכון כמות: יקב קולאן (10)" }));
    expect(await screen.findByText("חשבונית 7")).toBeInTheDocument();
    await user.type(screen.getByLabelText(/סיבה/), "פקק");
    await user.click(screen.getByRole("button", { name: "רישום" }));
    await waitFor(() =>
      expect(sent[0]).toMatchObject({
        url: "/api/stock/breakage",
        body: { wine_id: "w1", bottles: "1", note: "פקק" },
      }),
    );
    await user.type(screen.getByLabelText("כמה בקבוקים יש עכשיו"), "7");
    await user.click(screen.getByRole("button", { name: "שמירה" }));
    await waitFor(() =>
      expect(sent[1]).toMatchObject({
        url: "/api/stock/count",
        body: { lines: [{ wine_id: "w1", bottles: "7" }] },
      }),
    );
  });

  it("offers to mark wines whose stock ran out", async () => {
    const user = open("/stock");
    const box = (await screen.findByText("לפי המלאי נגמרו, אבל עדיין בתפריט")).closest("section")!;
    await user.click(within(box).getByRole("button", { name: "אזל" }));
    await waitFor(() =>
      expect(sent[0]).toMatchObject({ url: "/api/listings/sold-out", body: { listing_ids: ["m-w2"] } }),
    );
  });

  it("lets staff see the amounts but not change them", async () => {
    role = "staff";
    open("/stock");
    expect(await screen.findByText("10")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /עדכון כמות/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "ספירת מלאי" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "סימון כאזל: יקב קולאן" })).toBeInTheDocument();
  });
});

describe("stock count", () => {
  it("sends only what was counted and keeps an unfinished count", async () => {
    localStorage.setItem("stock-count-r", JSON.stringify({ w3: "4" }));
    const user = open("/stock/count");
    expect(await screen.findByLabelText("נספרו: יקב רוז")).toHaveValue("4");
    const input = screen.getByLabelText("נספרו: יקב קולאן");
    await user.type(input, "x");
    await user.click(screen.getByRole("button", { name: "שמירת 2 יינות" }));
    expect(screen.getByRole("alert")).toHaveTextContent("מספר לא תקין");
    await user.clear(input);
    await user.type(input, "5.5");
    expect(JSON.parse(localStorage.getItem("stock-count-r")!)).toEqual({ w3: "4", w1: "5.5" });
    await user.click(screen.getByRole("button", { name: "שמירת 2 יינות" }));
    await waitFor(() =>
      expect(sent[0]?.body).toEqual({
        lines: [{ wine_id: "w1", bottles: "5.5" }, { wine_id: "w3", bottles: "4" }],
      }),
    );
    await waitFor(() => expect(localStorage.getItem("stock-count-r")).toBeNull());
  });
});

describe("import", () => {
  it("maps columns, matches items and imports", async () => {
    const user = open("/sales/import");
    await user.upload(await screen.findByLabelText("בחירת קובץ"), new File(["x"], "pos.csv", { type: "text/csv" }));
    const quantity = await screen.findByLabelText("כמות");
    expect(screen.getByRole("button", { name: "המשך" })).toBeDisabled();
    await user.selectOptions(quantity, "כמות");
    await user.click(screen.getByRole("button", { name: "המשך" }));

    expect(await screen.findByText(/כבר יובאו מכירות/)).toBeInTheDocument();
    expect(screen.getByText(/תאריך לא תקין/)).toBeInTheDocument();
    const guess = within(screen.getByRole("listitem", { name: "כוס בלאן" }));
    expect(guess.getByText(/כדאי לבדוק/)).toBeInTheDocument();
    expect(guess.getByRole("radio", { name: "כוס" })).toBeChecked();
    await user.click(guess.getByRole("button", { name: "לא לייבא" }));

    await user.click(screen.getByText("לא ייובאו (2)"));
    await user.click(screen.getAllByRole("button", { name: "שיוך ליין" })[1]!);
    expect(screen.getByRole("button", { name: "ייבוא המכירות" })).toBeDisabled();
    const bread = within(screen.getByRole("listitem", { name: "לחם" }));
    await user.type(bread.getByLabelText("היין"), "רוז");
    await user.click(bread.getByRole("button", { name: /רוז/ }));
    await user.click(screen.getByRole("button", { name: "ייבוא המכירות" }));
    await waitFor(() => expect(sent).toHaveLength(3));
    expect(sent[2]).toMatchObject({
      url: "/api/sales/import",
      body: {
        mapping: { item: 1, quantity: 2, date: 0 },
        sold_on: null,
        choices: [
          { key: "colin", wine_id: "w1", unit: "bottle" },
          { key: "blanc", wine_id: null, unit: "glass" },
          { key: "bread", wine_id: "w3", unit: "bottle" },
        ],
      },
    });
  });
});
