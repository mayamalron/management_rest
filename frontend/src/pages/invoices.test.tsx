import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import type { Invoice, InvoiceLine, InvoiceMailbox, Role, Wine } from "../api/types";
import { mockFetch, renderWithProviders } from "../test/utils";

const wine = (id: string, name: string): Wine => ({
  id,
  producer: "יקב",
  name,
  vintage: null,
  color: "white",
  country: null,
  region: null,
  grapes: null,
  bottle_size_ml: 750,
  notes: null,
  listing: null,
});

const line = (id: string, changes: Partial<InvoiceLine>): InvoiceLine => ({
  id,
  raw_text: `raw ${id}`,
  action: "match",
  quantity: 6,
  unit_cost: "62.00",
  line_total: "372.00",
  matched_wine_id: "w1",
  match_confidence: "1.000",
  wine: {
    producer: "חדש",
    name: "יין",
    vintage: 2021,
    color: "red",
    country: null,
    region: null,
    grapes: null,
    bottle_size_ml: 750,
  },
  uncertain: [],
  net_unit_cost: "62.00",
  last_cost: null,
  adds_up: true,
  ...changes,
});

const extracted = (): Invoice => ({
  id: "i1",
  status: "extracted",
  reading: false,
  error: null,
  document_type: "invoice",
  supplier: "ספק א",
  supplier_id: null,
  supplier_name: "ספק א",
  invoice_number: "100",
  invoice_date: "2026-12-14",
  total_amount: "877.92",
  filename: "a.pdf",
  email_from: null,
  created_at: "2026-12-15T10:00:00Z",
  page_count: 1,
  prices_include_vat: false,
  vat_rate: "18.00",
  subtotal_amount: "744.00",
  vat_amount: "133.92",
  lines: [
    line("l1", { match_confidence: "0.700", last_cost: "60.00" }),
    line("l2", { action: "create", matched_wine_id: null, match_confidence: null, uncertain: ["quantity"] }),
    line("l3", { action: "skip", matched_wine_id: null, quantity: null }),
  ],
  warnings: ["lines_dont_add_up"],
  summary: { bottles: 12, new_wines: 1, net_total: "744.00" },
  follow_ups: [],
});

let role: Role;
let invoice: Invoice;
let wines: Wine[];
let mailbox: InvoiceMailbox;
let sent: { method: string; url: string; body: unknown }[];
let replies: Record<string, { status: number; body?: unknown }>;

beforeEach(() => {
  role = "sommelier";
  invoice = extracted();
  wines = [wine("w1", "לבן"), wine("w2", "אחר")];
  mailbox = { address: null, checked_at: null, error: null, attention: [] };
  sent = [];
  replies = {};
  mockFetch((url, init) => {
    const method = init?.method ?? "GET";
    if (method !== "GET") {
      const body = typeof init?.body === "string" ? JSON.parse(init.body) : init?.body;
      sent.push({ method, url, body });
    }
    const reply = replies[`${method} ${url}`];
    if (reply) return reply;
    if (url === "/api/auth/me")
      return {
        status: 200,
        body: { id: "u", email: "a@example.com", full_name: null, role, restaurant: { id: "r", name: "בוב" } },
      };
    if (url === "/api/wines") return { status: 200, body: wines };
    if (url === "/api/invoice-mailbox") return { status: 200, body: mailbox };
    if (url === "/api/suppliers") return { status: 200, body: [] };
    if (url === "/api/invoices" && method === "GET") return { status: 200, body: [invoice] };
    if (url === "/api/invoices/i1" && method === "PUT") invoice = { ...invoice, status: "reviewed" };
    if (url === "/api/invoices/i1/confirm") invoice = { ...invoice, status: "confirmed" };
    if (url.startsWith("/api/invoices/i1") || url === "/api/invoices") return { status: 200, body: invoice };
    return { status: 200, body: {} };
  });
});
afterEach(() => vi.unstubAllGlobals());

const open = (route = "/invoices/i1") => {
  renderWithProviders(<App />, { route });
  return userEvent.setup();
};
const row = (n: number) => within(screen.getByRole("listitem", { name: `שורה ${n}` }));

describe("invoices", () => {
  it("uploads a file, reads it and opens the review", async () => {
    invoice = { ...invoice, status: "uploaded", lines: [] };
    const user = open("/invoices");
    replies["POST /api/invoices/i1/read"] = { status: 200, body: extracted() };
    await user.upload(
      await screen.findByLabelText("העלאת חשבונית"),
      new File(["x"], "a.pdf", { type: "application/pdf" }),
    );
    expect(await screen.findByRole("img", { name: "עמוד 1 של החשבונית" })).toHaveAttribute(
      "src",
      "/api/invoices/i1/pages/1",
    );
    await waitFor(() =>
      expect(sent.map((s) => `${s.method} ${s.url}`)).toEqual([
        "POST /api/invoices",
        "POST /api/invoices/i1/read",
      ]),
    );
    expect(sent[0]!.body).toBeInstanceOf(FormData);
  });

  it("shows invoices that came by email and emails that need a person", async () => {
    invoice = { ...invoice, email_from: "יקב <office@winery.example>" };
    mailbox = {
      address: "bills@example.com",
      checked_at: "2026-12-31T10:05:00Z",
      error: null,
      attention: [
        {
          id: "m1",
          sender: "ספק ב",
          subject: "חשבונית חדשה",
          sent_at: "2026-12-30T10:00:00Z",
          invoice_count: 0,
          problems: [{ filename: null, code: "mail_no_file" }],
        },
      ],
    };
    const user = open("/invoices");
    expect(await screen.findByText("bills@example.com")).toBeInTheDocument();
    expect(screen.getByText("31/12/2026 12:05")).toBeInTheDocument();
    expect(await screen.findByText("יקב <office@winery.example>")).toBeInTheDocument();
    expect(screen.getByText("מייל אחד לטיפול")).toBeInTheDocument();
    expect(screen.getByText(/אולי יש בו קישור/)).toBeInTheDocument();
    mailbox = { ...mailbox, attention: [] };
    await user.click(screen.getByRole("button", { name: "טופל" }));
    await waitFor(() => expect(screen.queryByText("מייל אחד לטיפול")).not.toBeInTheDocument());
    expect(sent.map((s) => `${s.method} ${s.url}`)).toEqual([
      "POST /api/invoice-mailbox/messages/m1/handled",
    ]);
  });

  it("says when the mailbox doesn't work, and nothing when there is none", async () => {
    mailbox = { ...mailbox, address: "bills@example.com", error: "mailbox_login" };
    open("/invoices");
    expect(await screen.findByRole("alert")).toHaveTextContent("סיסמת האפליקציה");
  });

  it("explains a refused file", async () => {
    replies["POST /api/invoices"] = { status: 409, body: { detail: "invoice_file_exists" } };
    const user = open("/invoices");
    await user.upload(
      await screen.findByLabelText("העלאת חשבונית"),
      new File(["x"], "a.pdf", { type: "application/pdf" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("הקובץ הזה כבר הועלה");
  });

  it("offers manual entry when the AI is not configured", async () => {
    invoice = { ...invoice, status: "uploaded", lines: [], supplier_name: null };
    replies["POST /api/invoices/i1/read"] = { status: 503, body: { detail: "ai_not_configured" } };
    const user = open();
    await user.click(await screen.findByRole("button", { name: "קריאת החשבונית" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("חסר מפתח Anthropic");
    await user.click(screen.getByRole("button", { name: "מילוי ידני" }));
    await user.click(screen.getByRole("button", { name: "הוספת שורה" }));
    expect(row(1).getByLabelText("היין אצלנו")).toBeInTheDocument();
  });

  it("highlights what is worth checking until it is corrected", async () => {
    const user = open();
    expect(await screen.findByText("סכום השורות לא שווה לסה\"כ החשבונית")).toBeInTheDocument();
    expect(row(1).getByText(/התאמה לא ודאית/)).toBeInTheDocument();
    expect(row(1).getByText(/בפעם הקודמת/)).toHaveTextContent("₪60");
    const quantity = row(2).getByLabelText(/בקבוקים/);
    expect(row(2).getByText(/כדאי לבדוק/)).toBeInTheDocument();
    await user.clear(quantity);
    await user.type(quantity, "12");
    expect(row(2).queryByText(/כדאי לבדוק/)).not.toBeInTheDocument();
    expect(row(3).queryByLabelText(/בקבוקים/)).not.toBeInTheDocument();
  });

  it("saves corrections, asks, and only then confirms", async () => {
    const user = open();
    await screen.findByRole("listitem", { name: "שורה 1" });
    await user.click(row(1).getByRole("button", { name: "החלפה" }));
    await user.type(row(1).getByLabelText("היין אצלנו"), "אחר");
    await user.click(row(1).getByRole("button", { name: /אחר/ }));
    await user.click(screen.getByRole("button", { name: "המשך לאישור" }));

    const box = within(await screen.findByRole("region", { name: "לקלוט את החשבונית?" }));
    expect(box.getByText("12 בקבוקים ייכנסו למלאי")).toBeInTheDocument();
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({
      method: "PUT",
      body: { supplier_name: "ספק א", prices_include_vat: false, subtotal_amount: "744" },
    });
    const { lines } = sent[0]!.body as { lines: Record<string, unknown>[] };
    expect(lines[0]).toMatchObject({ id: "l1", matched_wine_id: "w2", quantity: 6, unit_cost: "62" });
    expect(lines[1]).toMatchObject({ action: "create", matched_wine_id: null });

    await user.click(box.getByRole("button", { name: "אישור וקליטה למלאי" }));
    expect(await screen.findByText(/החשבונית נקלטה/)).toBeInTheDocument();
    expect(sent.at(-1)!.url).toBe("/api/invoices/i1/confirm");
  });

  it("does not continue while details are missing, but saves unfinished work", async () => {
    invoice.prices_include_vat = null;
    invoice.lines[1]!.wine.color = null;
    const user = open();
    await screen.findByRole("listitem", { name: "שורה 1" });
    await user.clear(row(1).getByLabelText(/בקבוקים/));
    await user.click(screen.getByRole("button", { name: "המשך לאישור" }));
    expect(row(1).getByRole("alert")).toHaveTextContent("מספר שלם");
    expect(row(2).getByRole("alert")).toHaveTextContent("שדה חובה");
    expect(sent).toEqual([]);
    await user.click(screen.getByRole("button", { name: "שמירה להמשך" }));
    expect(await screen.findByText("החשבונית נשמרה")).toBeInTheDocument();
    expect(sent[0]!.body).toMatchObject({ prices_include_vat: null });
  });

  it("keeps unsaved edits when visiting another screen", async () => {
    const user = open();
    await screen.findByRole("listitem", { name: "שורה 1" });
    await user.type(screen.getByLabelText("מספר חשבונית"), "77");
    await user.click(screen.getByRole("link", { name: "כל החשבוניות" }));
    await user.click(await screen.findByRole("link", { name: /ספק א/ }));
    expect(await screen.findByLabelText("מספר חשבונית")).toHaveValue("10077");
  });

  it("offers menu prices and returning sold-out wines after confirming", async () => {
    const sold = wine("w2", "אחר");
    sold.listing = {
      id: "m2", section: "לבנים", bottle_price: "210.00", glass_price: null,
      display_order: 1, is_active: true, sold_out: true, sold_out_at: "2026-12-01T10:00:00Z",
    };
    wines = [wine("w1", "לבן"), sold];
    invoice = {
      ...invoice,
      status: "confirmed",
      follow_ups: [
        { wine_id: "w1", listing_id: null, suggested_price: "185.00" },
        { wine_id: "w2", listing_id: "m2", suggested_price: null },
      ],
    };
    const user = open();
    const price = await screen.findByLabelText("מחיר בתפריט (₪)");
    expect(price).toHaveValue("185");
    await user.clear(price);
    await user.type(price, "190");
    await user.click(screen.getByRole("button", { name: "הוספה לתפריט" }));
    await waitFor(() => expect(sent[0]).toMatchObject({
      method: "PUT",
      url: "/api/wines/w1",
      body: { name: "לבן", listing: { bottle_price: "190", section: "לבנים", is_active: true } },
    }));
    await user.click(screen.getByRole("button", { name: "החזרה לתפריט" }));
    await waitFor(() => expect(sent.at(-1)).toMatchObject({
      url: "/api/listings/available",
      body: { listing_ids: ["m2"] },
    }));
  });

  it("deletes only after a second press", async () => {
    replies["DELETE /api/invoices/i1"] = { status: 204 };
    const user = open();
    await user.click(await screen.findByRole("button", { name: "מחיקת החשבונית" }));
    expect(sent).toEqual([]);
    await user.click(screen.getByRole("button", { name: /לחיצה נוספת/ }));
    await waitFor(() => expect(sent[0]).toMatchObject({ method: "DELETE" }));
  });

  it("is hidden from staff", async () => {
    role = "staff";
    open("/invoices");
    expect(await screen.findByRole("heading", { name: "יינות" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "חשבוניות" })).not.toBeInTheDocument();
  });
});
