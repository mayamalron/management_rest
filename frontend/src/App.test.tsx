import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "./App";
import type { Me, Wine } from "./api/types";
import { mockFetch, renderWithProviders } from "./test/utils";

const me: Me = {
  id: "u1",
  email: "owner@example.com",
  full_name: null,
  role: "owner",
  restaurant: { id: "r1", name: "מסעדת בדיקה" },
};

const wines: Wine[] = [
  {
    id: "w1",
    producer: "Domaine Test",
    name: "Cuvée Rouge",
    vintage: 2020,
    color: "red",
    country: "צרפת",
    region: "Rhône",
    grapes: "Syrah",
    bottle_size_ml: 750,
    notes: null,
    listing: { id: "l1", section: "אדומים", bottle_price: "250.00", glass_price: "55.00", display_order: 10, is_active: true, sold_out: false, sold_out_at: null },
  },
  {
    id: "w2",
    producer: "Bulles",
    name: "Brut",
    vintage: null,
    color: "sparkling",
    country: "צרפת",
    region: "Champagne",
    grapes: null,
    bottle_size_ml: 750,
    notes: null,
    listing: { id: "l2", section: "מבעבעים", bottle_price: "690.00", glass_price: null, display_order: 10, is_active: true, sold_out: true, sold_out_at: "2026-12-01T20:00:00Z" },
  },
];

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "csrf_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
});

describe("auth flow", () => {
  it("redirects to login, shows an error on bad credentials, then logs in", async () => {
    let loggedIn = false;
    const fetchMock = mockFetch((url, init) => {
      if (url === "/api/auth/me") return loggedIn ? { status: 200, body: me } : { status: 401, body: { detail: "not_authenticated" } };
      if (url === "/api/auth/login") {
        const body = JSON.parse(String(init?.body));
        if (body.password !== "good") return { status: 401, body: { detail: "invalid_credentials" } };
        loggedIn = true;
        return { status: 200, body: me };
      }
      if (url === "/api/wines") return { status: 200, body: wines };
      return { status: 404 };
    });

    renderWithProviders(<App />, { route: "/wines" });
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("אימייל"), "owner@example.com");
    await user.type(screen.getByLabelText("סיסמה"), "bad");
    await user.click(screen.getByRole("button", { name: "כניסה" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("האימייל או הסיסמה שגויים");

    await user.clear(screen.getByLabelText("סיסמה"));
    await user.type(screen.getByLabelText("סיסמה"), "good");
    await user.click(screen.getByRole("button", { name: "כניסה" }));

    // Wines page, grouped: sparkling section comes before red.
    const headings = await screen.findAllByRole("heading", { level: 2 });
    expect(headings.map((h) => h.textContent)).toEqual(["מבעבעים", "אדומים"]);
    expect(screen.getByText("₪250")).toBeInTheDocument();
    expect(screen.getByText("אזל")).toBeInTheDocument();
    expect(screen.getAllByText("מסעדת בדיקה").length).toBeGreaterThan(0);
    expect(fetchMock).toHaveBeenCalledWith("/api/auth/login", expect.objectContaining({ method: "POST" }));
  });

  it("sends the CSRF header on state-changing requests", async () => {
    document.cookie = "csrf_token=abc123";
    const fetchMock = mockFetch((url) => {
      if (url === "/api/auth/me") return { status: 200, body: me };
      if (url === "/api/wines") return { status: 200, body: [] };
      if (url === "/api/auth/logout") return { status: 204 };
      return { status: 404 };
    });
    renderWithProviders(<App />, { route: "/wines" });
    const user = userEvent.setup();
    const [logoutBtn] = await screen.findAllByRole("button", { name: "יציאה" });
    await user.click(logoutBtn!);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/auth/logout", expect.anything()));
    const call = fetchMock.mock.calls.find(([u]) => u === "/api/auth/logout")!;
    expect(new Headers(call[1]?.headers).get("X-CSRF-Token")).toBe("abc123");
  });
});

describe("layout", () => {
  it("is RTL-ready with all five sections in the navigation", async () => {
    mockFetch((url) => (url === "/api/auth/me" ? { status: 200, body: me } : { status: 200, body: [] }));
    renderWithProviders(<App />, { route: "/sales" });
    expect(await screen.findByRole("heading", { name: "מכירות ומלאי" })).toBeInTheDocument();
    const [nav] = screen.getAllByRole("navigation");
    for (const label of ["יינות", "תפריט", "חשבוניות", "מכירות ומלאי", "תמחור"]) {
      expect(nav).toHaveTextContent(label);
    }
  });
});
