import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { App } from "../App";
import type { Role, Supplier, Wine } from "../api/types";
import { israelDay } from "../lib/format";
import { mockFetch, renderWithProviders } from "../test/utils";

function wine(id: string, name: string, over: Partial<Wine> = {}): Wine {
  return {
    id,
    producer: "יקב",
    name,
    vintage: null,
    color: "red",
    country: null,
    region: null,
    grapes: null,
    bottle_size_ml: 750,
    notes: null,
    listing: {
      id: `l-${id}`,
      section: "אדום",
      bottle_price: "210.00",
      glass_price: null,
      display_order: 10,
      is_active: true,
      sold_out: false,
      sold_out_at: null,
    },
    ...over,
  };
}

/** A tiny in-memory API that records state-changing requests. */
let role: Role;
let wines: Wine[];
let suppliers: Supplier[];
let sent: { method: string; url: string; body: unknown }[];
let failWith: { status: number; body: unknown } | null;

beforeEach(() => {
  role = "sommelier";
  wines = [wine("w1", "ראשון"), wine("w2", "שני")];
  suppliers = [];
  sent = [];
  failWith = null;
  mockFetch((url, init) => {
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    if (method !== "GET") {
      sent.push({ method, url, body });
      if (failWith) return failWith;
    }
    if (url === "/api/auth/me")
      return {
        status: 200,
        body: { id: "u", email: "a@example.com", full_name: null, role, restaurant: { id: "r", name: "בוב" } },
      };
    if (url.endsWith("/price-history"))
      return {
        status: 200,
        body: [{ id: "p1", bottle_price: "210.00", glass_price: null, changed_at: "2026-12-01T10:00:00Z" }],
      };
    if (url === "/api/listings/sold-out" || url === "/api/listings/available") {
      const soldOut = url.endsWith("sold-out");
      const at = soldOut ? "2026-12-29T20:00:00Z" : null;
      const ids: string[] = body.listing_ids;
      wines = wines.map((w) =>
        ids.includes(w.listing!.id)
          ? { ...w, listing: { ...w.listing!, sold_out: soldOut, sold_out_at: at } }
          : w,
      );
      return { status: 200, body: { changed_ids: ids } };
    }
    if (url === "/api/wines/w1/restore") {
      wines = [wine("w1", "ראשון"), ...wines];
      return { status: 200, body: wines[0] };
    }
    if (url === "/api/wines/w1" && method === "DELETE") {
      wines = wines.filter((w) => w.id !== "w1");
      return { status: 204 };
    }
    if (url === "/api/wines") return { status: 200, body: method === "GET" ? wines : wines[0] };
    if (url.startsWith("/api/wines/")) return { status: 200, body: wines[0] };
    if (url === "/api/suppliers" && method === "POST") {
      suppliers = [{ id: "s1", ...body }];
      return { status: 201, body: suppliers[0] };
    }
    if (url === "/api/suppliers") return { status: 200, body: suppliers };
    return { status: 404, body: { detail: "nope" } };
  });
});
afterEach(() => vi.unstubAllGlobals());

const open = (route: string) => {
  renderWithProviders(<App />, { route });
  return userEvent.setup();
};

describe("sold out", () => {
  it("marks a wine with one tap and undoes it", async () => {
    role = "staff";
    const user = open("/sold-out");
    await user.click(await screen.findByRole("button", { name: "סימון כאזל: יקב ראשון" }));
    expect(await screen.findByRole("button", { name: "חזר למלאי: יקב ראשון" })).toBeInTheDocument();
    expect(sent).toEqual([
      { method: "POST", url: "/api/listings/sold-out", body: { listing_ids: ["l-w1"], sold_out_on: null } },
    ]);
    await user.click(await screen.findByRole("button", { name: "ביטול הפעולה" }));
    expect(await screen.findByRole("button", { name: "סימון כאזל: יקב ראשון" })).toBeInTheDocument();
    expect(sent[1]).toMatchObject({ url: "/api/listings/available", body: { listing_ids: ["l-w1"] } });
  });

  it("records a batch as sold out yesterday", async () => {
    const user = open("/sold-out");
    await user.click(await screen.findByRole("button", { name: "סימון מרובה" }));
    for (const box of await screen.findAllByRole("checkbox")) await user.click(box);
    await user.click(screen.getByRole("button", { name: "סימון 2 יינות" }));
    expect(await screen.findByText("2 יינות סומנו כאזלו")).toBeInTheDocument();
    expect(sent[0]!.body).toEqual({
      listing_ids: ["l-w1", "l-w2"],
      sold_out_on: israelDay(new Date(), 1),
    });
  });

  it("puts the wine back and explains when the request fails", async () => {
    failWith = { status: 404, body: { detail: "listing_not_found" } };
    const user = open("/sold-out");
    await user.click(await screen.findByRole("button", { name: "סימון כאזל: יקב ראשון" }));
    expect(await screen.findByText(/כבר לא בתפריט/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "סימון כאזל: יקב ראשון" })).toBeInTheDocument();
  });

  it("finds wines by search", async () => {
    const user = open("/sold-out");
    await user.type(await screen.findByRole("searchbox"), "שני");
    expect(screen.queryByText("ראשון")).not.toBeInTheDocument();
    expect(screen.getByText("שני")).toBeInTheDocument();
  });
});

describe("wine form", () => {
  it("validates, then creates a wine in the section its color already uses", async () => {
    const user = open("/wines/new");
    const save = await screen.findByRole("button", { name: "שמירה" });
    await user.click(save);
    expect(screen.getAllByRole("alert").length).toBe(3); // producer, name, price
    expect(sent).toEqual([]);

    await user.type(screen.getByLabelText("יצרן"), "פוראדורי");
    await user.type(screen.getByLabelText("שם היין"), "טרולדגו");
    await user.selectOptions(screen.getByLabelText("סוג"), "red");
    expect(screen.getByLabelText("קטגוריה בתפריט")).toHaveValue("אדום");
    await user.type(screen.getByLabelText("מחיר בקבוק (₪)"), "62.5");
    await user.click(save);
    expect(await screen.findByText("היין נשמר")).toBeInTheDocument();
    expect(sent[0]).toMatchObject({
      method: "POST",
      url: "/api/wines",
      body: {
        name: "טרולדגו",
        vintage: null,
        color: "red",
        listing: { section: "אדום", bottle_price: "62.5", glass_price: null, is_active: true },
      },
    });
  });

  it("takes a wine off the menu, keeping its prices", async () => {
    const user = open("/wines/w1");
    expect(await screen.findByText("01/12/2026")).toBeInTheDocument();
    expect(screen.getByLabelText("מחיר בקבוק (₪)")).toHaveValue("210");
    await user.click(screen.getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "שמירה" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({
      method: "PUT",
      url: "/api/wines/w1",
      body: { listing: { bottle_price: "210.00", is_active: false } },
    });
  });

  it("shows the server's reason in Hebrew and keeps the form", async () => {
    failWith = { status: 409, body: { detail: "wine_exists" } };
    const user = open("/wines/w1");
    await user.click(await screen.findByRole("button", { name: "שמירה" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("כבר קיים");
    expect(screen.getByLabelText("שם היין")).toHaveValue("ראשון");
  });

  it("archives with undo", async () => {
    const user = open("/wines/w1");
    await user.click(await screen.findByRole("button", { name: "הסרת היין" }));
    await waitFor(() => expect(screen.queryByText("ראשון")).not.toBeInTheDocument());
    await user.click(await screen.findByRole("button", { name: "ביטול הפעולה" }));
    expect(await screen.findByText("ראשון")).toBeInTheDocument();
  });

  it("is closed to staff", async () => {
    role = "staff";
    open("/wines/new");
    expect(await screen.findByRole("heading", { name: "יינות" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "הוספת יין" })).not.toBeInTheDocument();
  });
});

describe("suppliers", () => {
  it("adds a supplier", async () => {
    const user = open("/suppliers");
    await user.click(await screen.findByRole("link", { name: "הוספת ספק" }));
    await user.type(await screen.findByLabelText("שם הספק"), "יבואן");
    await user.type(screen.getByLabelText("טלפון"), "03-1234567");
    await user.click(screen.getByRole("button", { name: "שמירה" }));
    const main = screen.getByRole("main");
    expect(await within(main).findByRole("link", { name: "יבואן" })).toBeInTheDocument();
    expect(within(main).getByRole("link", { name: "03-1234567" })).toHaveAttribute("href", "tel:03-1234567");
  });
});
