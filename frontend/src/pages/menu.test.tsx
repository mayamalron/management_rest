import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import type { Menu, MenuWine, Role } from "../api/types";
import { countryGroups } from "../lib/menuOrder";
import { mockFetch, renderWithProviders } from "../test/utils";

const wine = (id: string, country: string | null = null, sold_out = false): MenuWine => ({
  listing_id: id,
  producer: "יקב",
  name: id,
  vintage: null,
  country,
  sold_out,
});

let role: Role;
let menu: Menu;
let sent: { method: string; url: string; body: unknown }[];
let failWith: { status: number; body: unknown } | null;

beforeEach(() => {
  role = "sommelier";
  sent = [];
  failWith = null;
  menu = {
    settings: { title: "תפריט היין", page_format: "booklet_a5", width_mm: null, height_mm: null },
    sections: [
      { name: "לבנים", by_country: true, wines: [wine("א", "צרפת"), wine("ב", "צרפת"), wine("ג", "ספרד")] },
      { name: "אדומים", by_country: false, wines: [wine("ד", null, true)] },
    ],
    history: [],
    up_to_date: false,
  };
  mockFetch((url, init) => {
    const method = init?.method ?? "GET";
    if (method !== "GET") {
      sent.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      if (failWith) return failWith;
    }
    if (url === "/api/auth/me")
      return {
        status: 200,
        body: { id: "u", email: "a@example.com", full_name: null, role, restaurant: { id: "r", name: "בוב" } },
      };
    if (url === "/api/menu") return { status: 200, body: menu };
    if (url === "/api/menu/preview") return { status: 200, body: "<p>preview</p>" };
    if (url === "/api/menu/pdfs") {
      const made = {
        id: "g1",
        created_at: "2026-12-30T10:00:00Z",
        created_by: "מיה",
        page_format: "booklet_a5" as const,
        page_count: 4,
        wine_count: 3,
      };
      menu = { ...menu, history: [made], up_to_date: true };
      return { status: 201, body: made };
    }
    if (url === "/api/menu/settings") return { status: 200, body: menu.settings };
    if (url === "/api/menu/order") return { status: 204 };
    return { status: 404, body: { detail: "nope" } };
  });
});
afterEach(() => vi.unstubAllGlobals());

const open = (route: string) => {
  renderWithProviders(<App />, { route });
  return userEvent.setup();
};

describe("menu page", () => {
  it("produces a PDF and offers it", async () => {
    const user = open("/menu");
    expect(await screen.findByText("עדיין לא הופק PDF")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "הפקת PDF" }));
    expect(await screen.findByRole("link", { name: "פתיחת ה-PDF" })).toHaveAttribute(
      "href",
      "/api/menu/pdfs/g1/file",
    );
    expect(screen.getByText("ה-PDF האחרון מעודכן")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /30\/12\/2026/ })).toBeInTheDocument();
  });

  it("explains a failed PDF", async () => {
    failWith = { status: 500, body: { detail: "menu_render_failed" } };
    const user = open("/menu");
    await user.click(await screen.findByRole("button", { name: "הפקת PDF" }));
    expect(await screen.findByText("הפקת ה-PDF נכשלה. נסו שוב.")).toBeInTheDocument();
  });

  it("shows the preview in a sandbox and trusts only its messages", async () => {
    open("/menu");
    const frame = (await screen.findByTitle("תצוגה מקדימה")) as HTMLIFrameElement;
    expect(frame).toHaveAttribute("sandbox", "allow-scripts");
    const data = { type: "menu-preview", height: 900, pages: 8, blank: 2, fit: 0.96 };
    fireEvent(window, new MessageEvent("message", { data, source: window }));
    expect(screen.queryByText(/8 עמודים/)).not.toBeInTheDocument();
    fireEvent(window, new MessageEvent("message", { data, source: frame.contentWindow }));
    expect(
      await screen.findByText("8 עמודים (2 מהם ריקים) · הטקסט הוקטן ב-4% כדי לחסוך דפים"),
    ).toBeInTheDocument();
    expect(frame.style.height).toBe("900px");
  });

  it("checks and saves a custom size", async () => {
    const user = open("/menu");
    await user.selectOptions(await screen.findByLabelText("גודל וסדר עמודים"), "custom");
    const width = screen.getByLabelText('רוחב (מ"מ)');
    await user.clear(width);
    await user.type(width, "20");
    await user.click(screen.getByRole("button", { name: "שמירה" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("בין 100 ל-600");
    expect(sent).toEqual([]);
    await user.type(width, "0");
    await user.click(screen.getByRole("button", { name: "שמירה" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]!.body).toEqual({
      title: "תפריט היין",
      page_format: "custom",
      width_mm: 200,
      height_mm: 210,
    });
  });

  it("lets staff look but not change", async () => {
    role = "staff";
    open("/menu");
    expect(await screen.findByTitle("תצוגה מקדימה")).toBeInTheDocument();
    for (const name of ["הפקת PDF", "שמירה"])
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "שינוי סדר" })).not.toBeInTheDocument();
  });
});

describe("menu order", () => {
  it("moves sections, countries and wines", async () => {
    const user = open("/menu/order");
    await user.click(await screen.findByRole("button", { name: "הזזה למטה: א יקב" }));
    await user.click(screen.getByRole("button", { name: "הזזה למעלה: ספרד" }));
    await user.click(screen.getByRole("button", { name: "הזזה למטה: לבנים" }));
    // The ends can't move further, and a wine stays inside its country.
    expect(screen.getByRole("button", { name: "הזזה למעלה: ספרד" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "הזזה למטה: ג יקב" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "שמירה" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toEqual({
      method: "PUT",
      url: "/api/menu/order",
      body: {
        sections: [
          { name: "אדומים", by_country: false, listing_ids: ["ד"] },
          { name: "לבנים", by_country: true, listing_ids: ["ג", "ב", "א"] },
        ],
      },
    });
    expect(await screen.findByRole("heading", { name: "תפריט היין" })).toBeInTheDocument();
  });

  it("reloads when the menu changed meanwhile", async () => {
    failWith = { status: 409, body: { detail: "menu_changed" } };
    const user = open("/menu/order");
    await user.click(await screen.findByRole("button", { name: "הזזה למטה: לבנים" }));
    menu = { ...menu, sections: [menu.sections[0]!] };
    await user.click(screen.getByRole("button", { name: "שמירה" }));
    expect(await screen.findByText(/התפריט השתנה בינתיים/)).toBeInTheDocument();
    await waitFor(() =>
      expect(within(screen.getByRole("main")).queryByText("אדומים")).not.toBeInTheDocument(),
    );
  });

  it("groups countries like the printed menu", () => {
    const groups = countryGroups([wine("1", "צרפת"), wine("2", "ספרד"), wine("3"), wine("4", "צרפת")]);
    expect(groups.map((g) => [g.country, g.wines.map((w) => w.name)])).toEqual([
      [null, ["3"]],
      ["צרפת", ["1", "4"]],
      ["ספרד", ["2"]],
    ]);
  });
});
