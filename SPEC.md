# Wine Program Manager — Product & Technical Spec

> This is module 1 of a larger AI restaurant-management platform (later modules: kitchen food cost, floor/staff forecasting, reservations/seating). Build the wine module well, but keep the architecture ready for the other modules (shared auth, multi-tenant, shared suppliers/invoices concepts).

## 1. The problem

A sommelier at an Israeli restaurant manages the wine list by hand:
- Supplier invoices (PDF / phone photos, usually in Hebrew, wine names often in English/French/Italian) arrive with new wines and price changes.
- Wines run out during service; the next day the sommelier must remove them from the list.
- The wine list is designed in **Photoshop** and re-edited manually every time something changes.
- Pricing is done by gut feeling; there is no easy view of cost vs. price vs. what other restaurants charge.
- There is no clear view of which wines sell and which sit in the cellar.

## 2. Goal of the MVP

A web app (Hebrew, RTL, works well on a phone and on a desktop) where the sommelier can:

1. **Upload an invoice** → AI extracts the wines, quantities and unit costs → the sommelier reviews/corrects → on confirm, inventory and costs are updated and new wines are created.
2. **Mark wines as sold out** (quick action, mobile-friendly) → they disappear from the menu.
3. **Generate the wine list as a print-ready PDF** from a template that reproduces the current Photoshop design — no more manual Photoshop edits.
4. **See sales and stock**: which wines sell, which don't, days-of-stock remaining.
5. **Get pricing help**: cost, current price, markup, comparison to prices other restaurants charge for the same/similar wine, and an AI-written pricing suggestion with reasoning.

## 3. Tech stack (decided)

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.x (typed ORM), Alembic migrations, Pydantic v2, pytest.
- **Database:** PostgreSQL 16.
- **Frontend:** React + TypeScript + Vite, TanStack Query, Tailwind CSS with full RTL support (`dir="rtl"`), Hebrew UI text.
- **AI:** Anthropic API (Claude) for invoice extraction (PDF and image input) and for pricing explanations. Use tool use / structured JSON output with a strict schema, validated by Pydantic. Model name comes from env var `ANTHROPIC_MODEL`.
- **PDF generation:** HTML/CSS template rendered to PDF with headless Chromium (Playwright) — chosen for reliable Hebrew/RTL and mixed-direction text.
- **File storage:** local volume in dev behind a small storage interface, so it can move to S3 later.
- **Infra:** Docker Compose (api, web, db). All secrets in `.env` (provide `.env.example`, never commit `.env`).

## 4. Data model (initial)

Every business table has `restaurant_id` (multi-tenant from day one), `created_at`, `updated_at`.

- **Restaurant** — id, name.
- **User** — id, restaurant_id, email, password hash, role (`owner`, `sommelier`, `staff`).
- **Supplier** — name, contact info.
- **Wine** — producer, name, vintage (nullable / "NV"), color/type (red, white, rosé, orange, sparkling, dessert, fortified), country, region, grapes, bottle size (ml), notes.
- **Invoice** — supplier, invoice number, date, original file path, status (`uploaded`, `extracted`, `reviewed`, `confirmed`, `failed`), raw AI output (JSONB).
- **InvoiceLine** — invoice, raw text as written on the invoice, quantity, unit cost, line total, matched wine (nullable), match confidence.
- **WineCost** — wine, supplier, unit cost, date, source invoice line. **Never overwrite costs — keep full price history.**
- **StockMovement** — wine, quantity delta, type (`received`, `sold`, `adjustment`, `breakage`), date, reference. Current stock = sum of movements.
- **MenuListing** — wine, category/section, bottle price, glass price (nullable), display order, is_active, sold_out flag, sold_out_at.
- **Sale** — wine, quantity (bottles or glasses), price, sold_at, source (`manual`, `pos_import`).
- **CompetitorPrice** — restaurant name, wine (matched to Wine, or free text), price, glass/bottle, date observed, source URL/notes.

## 5. Key flows

### 5.1 Invoice upload & extraction
1. Upload PDF/JPG/PNG/HEIC (validate type and size).
2. Send to Claude with a prompt that extracts: supplier, invoice number, date, and lines (raw description, producer, wine name, vintage, bottle size, quantity, unit cost, total). Prices are in ILS; detect whether prices include VAT (מע"מ) and normalize to pre-VAT cost, storing the flag.
3. **Matching:** for each line, try to match an existing Wine (normalize text, fuzzy match, then let Claude disambiguate if needed). Return a confidence score.
4. **Review screen:** a table showing the original invoice image next to the extracted lines. The sommelier can edit any field, pick a different matched wine, or create a new one. Low-confidence fields are highlighted.
5. On **Confirm:** create wines, WineCost records, `received` stock movements, and offer "add new wines to the menu" with a suggested price.
6. Validate that the line totals add up to the invoice total; warn if they don't.

### 5.2 Sold out
- A mobile-first screen: search/scroll the active list, one tap to mark sold out (with undo).
- "Yesterday's sold-out" batch entry is supported (multi-select).
- Sold-out wines are removed from the generated menu. If stock arrives again via an invoice, suggest re-activating.

### 5.3 Menu generation
- An HTML/CSS template that reproduces the restaurant's current Photoshop design (fonts, colors, logo, background, section layout). **Until the real design is provided, build a clean, elegant placeholder template** and make the template easy to swap (Jinja2 template + CSS file + assets folder).
- Sections ordered by color/type, then region, with configurable order.
- Mixed-direction text must render correctly (Hebrew headings, Latin wine names, numbers/prices).
- Handle variable list length: automatic pagination, no orphaned section headings.
- Output: PDF (A4 and a configurable custom size) + an HTML preview in the app.
- Keep a history of generated menus (date, file).

### 5.4 Sales & stock
- Phase 1: manual sale entry and CSV import (POS export; build a column-mapping step because POS formats vary).
- Dashboard: top sellers, slow movers (no sales in N days), stock on hand, estimated days of stock, stock value at cost.

### 5.5 Pricing assistant
- For each wine: latest cost, current price, markup multiplier, gross margin %, for both bottle and glass. (For glass: assume a configurable number of glasses per bottle, default 5.)
- Competitor comparison from `CompetitorPrice` (Phase 1: manual entry + CSV import; no scraping yet).
- Rule-based flags: margin below a configurable target, cost increased since the price was set, price far from the competitor median.
- "Suggest price" button: Claude gets the numbers and returns a suggested price with a short Hebrew explanation. **The numbers are always computed in code, never by the model.** The model only explains and suggests.
- Round suggested prices to sensible menu prices (configurable, e.g. to the nearest ₪5 or ending in 9).

## 6. Principles

- **Human in the loop:** AI proposes; the user confirms. Nothing AI-extracted changes inventory or prices without confirmation.
- **Money:** use `Decimal` / Postgres `NUMERIC`, never floats. Currency is ILS.
- **Auditability:** keep original invoice files and raw AI output; keep cost and price history.
- **Hebrew first:** all UI strings in Hebrew, RTL layout, dates in DD/MM/YYYY, Israel timezone (Asia/Jerusalem).
- **Mobile-friendly:** the sommelier often uses a phone on the floor.
- **Security:** auth on all endpoints, role-based access, every query scoped by `restaurant_id`, file-upload validation, secrets only in env.
- **Testability:** the AI client sits behind an interface with a fake implementation for tests. Include sample invoices in `fixtures/`.

## 7. Build phases (do them in order; stop for review after each)

1. **Foundation:** repo structure, Docker Compose, FastAPI app, Postgres, Alembic, auth (email + password, JWT), React app shell with RTL Hebrew layout and navigation. Seed script with a demo restaurant, a user, ~30 wines, and a menu.
2. **Wines & menu listings:** CRUD for wines, suppliers, and menu listings; the sold-out flow.
3. **Menu PDF generation** with the placeholder template.
4. **Invoice upload → extraction → review → confirm**, including matching and stock/cost updates.
5. **Sales & stock dashboard** (manual entry + CSV import).
6. **Pricing assistant** (calculations, flags, competitor prices, AI suggestion).

Each phase: migrations, API, UI, tests, and README updated with how to run it.

## 8. Git & GitHub workflow (required)

All work must be backed up to my GitHub repository continuously, so it is safe and others can follow the progress.

- If the folder is not a git repo yet, run `git init`, create `.gitignore` first (Python, Node, `.env`, `node_modules/`, `__pycache__/`, uploaded invoice files, generated PDFs, Docker volumes), then connect it to my GitHub repo (use the `gh` CLI if available, or ask me for the remote URL).
- **Commit small and often:** commit after every meaningful working step (not one giant commit per phase), with clear messages, e.g. `feat(invoices): extract lines from uploaded PDF`, `fix(menu): RTL alignment of prices`.
- **Push after every commit** (or at minimum after every completed sub-task), so GitHub is always up to date.
- Work on a branch per phase (`phase-1-foundation`, `phase-2-wines`, ...). When a phase is done and tests pass, open a Pull Request to `main` with a summary of what was built and how to test it, and let me review/merge it.
- **Never commit secrets:** `.env`, API keys, passwords, real customer data. Only `.env.example` with placeholder values. Before every commit, check that no secret is staged.
- Do not commit real supplier invoices unless I explicitly approve; use anonymized samples in `fixtures/`.
- Keep `README.md` updated so anyone who opens the repo understands what the project is, how to run it locally, and the current status of each phase.
- Never force-push or rewrite history on `main`.

## 9. Out of scope for now

POS live integrations, web scraping of competitor menus, kitchen/food-cost module, floor forecasting, reservations, payments, native mobile apps.

## 10. Repo layout (suggested)

```
/backend
  app/            # api routers, models, schemas, services, ai/, pdf/
  alembic/
  tests/
  fixtures/       # sample invoices
/frontend
  src/
/menu_templates
  default/        # template.html.j2, style.css, assets/
docker-compose.yml
.env.example
README.md
SPEC.md
```
