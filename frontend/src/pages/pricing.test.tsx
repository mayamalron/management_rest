import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import type { CompetitorPrice, Role, UnitFigures, Wine, WinePricing, WinePricingDetails } from "../api/types";
import { mockFetch, renderWithProviders } from "../test/utils";

const wine = (id: string, name: string): Wine => ({
  id, producer: "יקב", name, vintage: null, color: "white", country: null, region: null,
  grapes: null, bottle_size_ml: 750, notes: null,
  listing: {
    id: `m-${id}`, section: "לבנים", bottle_price: "250.00", glass_price: null,
    display_order: 1, is_active: true, sold_out: false, sold_out_at: null,
  },
});

const none: UnitFigures = {
  price: null, cost: null, markup: null, margin_percent: null, cost_when_priced: null,
  competitor_median: null, competitor_count: 0, competitor_gap_percent: null, flags: [],
};
const risen: WinePricing = {
  wine_id: "w1", unit_cost: "90.00", cost_date: "2026-12-20", glass: none,
  bottle: {
    ...none, price: "250.00", cost: "90.00", markup: "2.8", margin_percent: "57.5",
    cost_when_priced: "80.00", competitor_median: "300.00", competitor_count: 1,
    competitor_gap_percent: "-16.7", flags: ["low_margin", "cost_up"],
  },
};
const unknown: WinePricing = {
  wine_id: "w2", unit_cost: null, cost_date: null, glass: none, bottle: { ...none, price: "250.00" },
};
const suggestion = {
  price: "270.00", explanation: "העלות עלתה, ולכן כדאי לעדכן.", created_at: "2026-12-29T10:00:00Z", outdated: false,
};
const seen: CompetitorPrice[] = [
  { id: "c1", competitor_name: "אלף", wine_id: "w1", wine_text: null, price: "300.00", unit: "bottle", observed_on: "2026-12-01", source: null },
  { id: "c2", competitor_name: "בית", wine_id: null, wine_text: "יין זר", price: "150.00", unit: "bottle", observed_on: "2026-12-01", source: "javascript:alert(1)" },
];

let role: Role;
let details: WinePricingDetails;
let sent: { method: string; url: string; body: unknown }[];

beforeEach(() => {
  role = "owner";
  sent = [];
  details = {
    figures: risen, ai_available: false,
    costs: [{ id: "k", unit_cost: "90.00", cost_date: "2026-12-20", supplier: "ספק" }],
    bottle: {
      options: [
        { kind: "keep", price: "250.00", markup: "2.8", margin_percent: "57.5" },
        { kind: "target", price: "270.00", markup: "3.0", margin_percent: "60.7" },
      ],
      suggestion: null,
    },
    glass: { options: [], suggestion: null },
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
    if (url === "/api/wines") return { status: 200, body: [wine("w1", "קולאן"), wine("w2", "בלאן")] };
    if (url === "/api/pricing")
      return {
        status: 200,
        body: {
          settings: { target_margin_percent: "60.0", competitor_gap_percent: 20, rounding: "nearest_5" },
          vat_percent: "18", glasses_per_bottle: "5", wines: [risen, unknown],
        },
      };
    if (url.endsWith("/suggest")) {
      details = { ...details, bottle: { ...details.bottle, suggestion } };
      return { status: 200, body: details };
    }
    if (url.startsWith("/api/pricing/wines/")) return { status: 200, body: details };
    if (url === "/api/competitor-prices") return { status: 200, body: seen };
    if (url.endsWith("/import/columns"))
      return {
        status: 200,
        body: {
          header: ["יין", "מחיר"], sample: [["קולאן", "300"]], row_count: 2,
          mapping: { wine: 0, price: 1, competitor: null, unit: null, date: null, source: null },
        },
      };
    if (url.endsWith("/import/check"))
      return {
        status: 200,
        body: {
          items: [
            { key: "colin", name: "קולאן", count: 1, wine_id: "w1", sure: false },
            { key: "zar", name: "יין זר", count: 1, wine_id: null, sure: false },
          ],
          row_count: 2, problems: [{ line: 4, code: "bad_price" }], problem_count: 1,
        },
      };
    if (url.endsWith("/import")) return { status: 201, body: { added: 2, already_there: 0 } };
    return { status: 200, body: {} };
  });
});
afterEach(() => vi.unstubAllGlobals());

const open = (route: string) => {
  renderWithProviders(<App />, { route });
  return userEvent.setup();
};

describe("pricing list", () => {
  it("starts with the wines worth checking", async () => {
    open("/pricing");
    const link = await screen.findByRole("link", { name: /קולאן/ });
    expect(link).toHaveTextContent("רווח נמוך מהיעד · העלות עלתה מאז שנקבע המחיר");
    expect(screen.queryByRole("link", { name: /בלאן/ })).not.toBeInTheDocument();
  });

  it("takes costs for the wines that have none", async () => {
    const user = open("/pricing");
    await user.click(await screen.findByRole("radio", { name: "בלי עלות (1)" }));
    await user.type(screen.getByLabelText(/עלות בקבוק.*בלאן/), "75{Enter}");
    await waitFor(() =>
      expect(sent).toContainEqual({ method: "POST", url: "/api/pricing/wines/w2/costs", body: { unit_cost: "75" } }),
    );
  });

  it("saves settings, but not impossible ones", async () => {
    const user = open("/pricing");
    await user.click(await screen.findByRole("button", { name: "הגדרות תמחור" }));
    const target = screen.getByLabelText(/יעד רווח/);
    await user.clear(target);
    await user.type(target, "99{Enter}");
    expect(screen.getByText("מספר בין 0 ל-95")).toBeInTheDocument();
    expect(sent).toEqual([]);
    await user.clear(target);
    await user.type(target, "65{Enter}");
    await waitFor(() =>
      expect(sent[0]?.body).toEqual({ target_margin_percent: "65", competitor_gap_percent: 20, rounding: "nearest_5" }),
    );
  });

  it("is not for staff", async () => {
    role = "staff";
    open("/pricing");
    expect(await screen.findByRole("heading", { name: "יינות" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "תמחור" })).not.toBeInTheDocument();
  });
});

describe("one wine", () => {
  it("sets a computed price, with undo", async () => {
    const user = open("/pricing/w1");
    expect(await screen.findByText(/כשנקבע המחיר העלות הייתה ₪80, ועכשיו היא ₪90/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "לקבוע את המחיר ל-₪270" }));
    const before = { section: "לבנים", bottle_price: "250.00", glass_price: null, is_active: true };
    await waitFor(() => expect(sent[0]?.body).toEqual({ ...before, bottle_price: "270.00" }));
    await user.click(await screen.findByRole("button", { name: "ביטול הפעולה" }));
    await waitFor(() => expect(sent[1]?.body).toEqual(before));
  });

  it("says why there is no advice without a key", async () => {
    open("/pricing/w1");
    expect(await screen.findByText(/אחרי שיוגדר מפתח Anthropic/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "המלצה עם הסבר" })).not.toBeInTheDocument();
  });

  it("shows the advice without changing the price", async () => {
    details.ai_available = true;
    const user = open("/pricing/w1");
    await user.click(await screen.findByRole("button", { name: "המלצה עם הסבר" }));
    expect(await screen.findByText(suggestion.explanation)).toBeInTheDocument();
    expect(sent.map((s) => s.url)).toEqual(["/api/pricing/wines/w1/suggest"]);
  });
});

describe("other restaurants", () => {
  it("links a price to a wine, and never links to a script", async () => {
    const user = open("/pricing/competitors");
    expect(await screen.findByText("javascript:alert(1)")).not.toHaveAttribute("href");
    await user.click(screen.getByRole("button", { name: "שיוך ליין" }));
    await user.type(screen.getByLabelText("היין אצלנו"), "בלאן");
    await user.click(screen.getByRole("button", { name: /בלאן/ }));
    await waitFor(() => expect(sent[0]).toMatchObject({ method: "PUT", url: "/api/competitor-prices/c2", body: { wine_id: "w2" } }));
  });

  it("adds a price", async () => {
    const user = open("/pricing/w1");
    await user.click(await screen.findByRole("button", { name: "הוספת מחיר" }));
    await user.click(screen.getAllByRole("button", { name: "שמירה" }).at(-1)!);
    expect(screen.getByText("שדה חובה")).toBeInTheDocument();
    await user.type(screen.getByLabelText("שם המסעדה"), "גימל");
    await user.type(screen.getByLabelText("מחיר (₪)"), "280");
    await user.click(screen.getAllByRole("button", { name: "שמירה" }).at(-1)!);
    await waitFor(() =>
      expect(sent[0]?.body).toMatchObject({ competitor_name: "גימל", wine_id: "w1", price: "280", unit: "bottle", source: null }),
    );
  });

  it("imports a file, keeping wines that aren't ours unlinked", async () => {
    const user = open("/pricing/competitors/import");
    await user.upload(await screen.findByLabelText("בחירת קובץ"), new File(["x"], "p.csv", { type: "text/csv" }));
    const next = await screen.findByRole("button", { name: "המשך" });
    expect(next).toBeDisabled(); // the file doesn't say which restaurant
    await user.type(screen.getByLabelText("כל המחירים הם מהמסעדה"), "אלף");
    await user.click(next);
    expect(await screen.findByText(/מחיר לא תקין/)).toBeInTheDocument();
    expect(within(screen.getByRole("listitem", { name: "קולאן" })).getByText(/כדאי לבדוק/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "ייבוא המחירים" }));
    await waitFor(() =>
      expect(sent.at(-1)?.body).toMatchObject({
        competitor_name: "אלף",
        choices: [{ key: "colin", wine_id: "w1" }, { key: "zar", wine_id: null }],
      }),
    );
  });
});
