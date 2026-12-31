# Wine Program Manager

Module 1 of an AI restaurant-management platform: a Hebrew (RTL), mobile-friendly web app for a restaurant sommelier to manage the wine program — supplier invoices, stock, sold-out wines, a print-ready wine list, sales, and pricing.

See [SPEC.md](SPEC.md) for the full product & technical spec.

## Status

| Phase | Scope | Status |
|---|---|---|
| 1 | Foundation: Docker, FastAPI, Postgres, Alembic, auth, RTL app shell, seed | ✅ Done |
| 2 | Wines, suppliers, menu listings CRUD; sold-out flow | ✅ Done |
| 3 | Menu PDF: booklet template, preview, ordering, history | ✅ Done |
| 4 | Invoice upload → AI extraction → review → confirm | ✅ Done |
| 5 | Sales & stock: manual entry, POS import, stock count, dashboard | ✅ Done |
| 6 | Pricing: margins, flags, other restaurants' prices, AI advice | ✅ Done |

## Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 (typed ORM), Alembic, Pydantic v2, pytest. Dependencies managed with [uv](https://docs.astral.sh/uv/).
- **Database:** PostgreSQL 16.
- **Frontend:** React + TypeScript + Vite, TanStack Query, React Router, Tailwind CSS v4 (RTL via logical utilities), Tel Aviv font (licensed, added locally: see [`frontend/public/fonts`](frontend/public/fonts/README.md)) with Heebo as fallback.
- **Infra:** Docker Compose (`db`, `api`, `web`).

## Run it locally

Requirements: Docker Desktop.

```bash
cp .env.example .env          # then edit: set passwords and a long random JWT_SECRET
docker compose up -d --build  # starts db, api (runs migrations on start) and web
docker compose exec api python -m app.seed   # restaurant, owner user, 114 wines, menu
```

- App: http://localhost:5173 — log in with `SEED_OWNER_EMAIL` / `SEED_OWNER_PASSWORD` from your `.env`.
- API docs (Swagger): http://localhost:8000/docs
- Re-create the demo data: `docker compose exec api python -m app.seed --reset`
- Add wines that are new in `menu.json` to an existing restaurant, without touching prices or details it already has: `docker compose exec api python -m app.seed --add-missing`

## Run it on a server

See [`deploy/README.md`](deploy/README.md): HTTPS, nightly backups, moving the data and updating.

## Using the app

- **יינות:** all the restaurant's wines by color, country and region. Search the list, add a wine, or tap one to edit its details, menu section and prices.
- **מלאי:** how many bottles there are of each wine. Tap the number to update it, record breakage or see what changed it; "ספירת מלאי" counts many wines at once. "אזל" marks a wine sold out with one tap, with undo, and "סימון מרובה" records several at once, dated yesterday or today. Staff see the amounts and mark wines sold out; only owners and sommeliers change amounts or see costs.
- **תפריט:** preview the printed menu, produce the PDF, and open earlier ones. "הוספה והסרה של יינות" puts wines from the list on the menu or takes them off; a wine that comes back keeps its price and place. "הגדרות הדפסה" sets the cover title and the page format; "שינוי סדר" sets the order of sections, countries and wines. Sold-out wines are left out.
- **חשבוניות:** upload a PDF or photo of a supplier invoice. The AI reads it, and you check the result next to the original: fields worth checking are marked, and each line is an existing wine, a new wine, or left out. Nothing changes in stock or costs until you confirm. After that the app offers to put new wines on the menu at a suggested price, and to bring back wines that were sold out. Owners and sommeliers only. Invoices can also arrive by email: see [`deploy/MAILBOX.md`](deploy/MAILBOX.md).
- **מכירות:** best sellers and slow movers for the last 7, 30 or 90 days. "הזנת מכירות" enters sales by hand; "ייבוא מהקופה" imports a CSV from any POS: choose which column is which and match its items with wines, and both are remembered for the next file. Recorded sales can be deleted. Owners and sommeliers only.
- **תמחור:** cost, price, markup and gross margin of every wine, by bottle and glass. "לבדיקה" lists wines on the menu whose margin is below the target, whose cost went up since the price was set, or whose price is far from other restaurants'. Costs come from confirmed invoices or are entered by hand under "בלי עלות", before VAT. Tap a wine to see prices worth considering and set one, with undo. "מחירים במסעדות אחרות" keeps what others charge, entered by hand or imported from a CSV. "הגדרות תמחור" sets the target margin, the gap worth checking and how prices are rounded. Owners and sommeliers only.
- **ספקים:** supplier contact details. On a phone it is under "עוד".

### Using AI

Put an Anthropic API key in `.env` (`ANTHROPIC_API_KEY`) and run `docker compose up -d`. Each invoice is sent to the Claude API and billed to that key. Without a key, invoices can be uploaded and filled in by hand.

With a key, a wine's pricing page also offers advice. All prices and margins are computed in code ([`pricing_math.py`](backend/app/services/pricing_math.py)); Claude only chooses one of the computed prices and explains it in Hebrew. An answer with a number that wasn't in the data is rejected, and no price changes until someone sets it. Names of suppliers and other restaurants are not sent.

After pulling a new version, run `docker compose up -d --build`: it installs new dependencies (from phase 3, headless Chromium for the PDF) and applies new migrations.

## Tests & checks

```bash
docker compose exec api pytest                 # backend (uses the wine_test database, auto-created)
docker compose exec api ruff check .           # backend lint
docker compose exec web npm test               # frontend unit/component tests
docker compose exec web npm run typecheck
docker compose exec web npm run lint
```

Tests use a fake AI. To check the real one against the sample invoices (needs a key and costs a little):
`docker compose exec -e RUN_AI_TESTS=1 api pytest tests/test_ai_live.py`

## Database migrations

```bash
docker compose exec api alembic revision --autogenerate -m "describe change"
docker compose exec api alembic upgrade head
```

A test (`test_models_match_migrations`) fails if a model changes without a migration.

## Architecture notes

- **Multi-tenant from day one.** Every business table has `restaurant_id`, `created_at`, `updated_at`. After authentication, the request's DB session is bound to the user's restaurant; a SQLAlchemy hook then adds `restaurant_id = …` to *every* ORM query (including joins and relationship loads) and stamps/validates `restaurant_id` on new rows. See `backend/app/core/db.py` and `backend/tests/test_tenancy.py`.
- **Auth.** Email + password (argon2). A JWT is stored in an `httpOnly`, `SameSite=Lax` cookie; state-changing requests must send the `X-CSRF-Token` header matching the `csrf_token` cookie (double-submit). Roles: `owner`, `sommelier`, `staff` (`require_role(...)`).
- **Money** is `NUMERIC(12,2)` / `Decimal` end to end and travels to the browser as decimal strings — never floats.
- **Wines are archived, not deleted**, so their history survives. A supplier can be deleted only while no invoice or cost refers to it.
- **Menu listings.** A wine has at most one (`wine.listing`); taking it off the menu sets `is_active` to false. Every price change is recorded in `menu_price_history`.
- **Permissions.** Owners and sommeliers edit wines, prices and suppliers. Staff can view them and mark wines sold out or available.
- **Cost history** (`wine_costs`) and **stock** (`stock_movements`, stock = sum of deltas) are append-only ledgers.
- **Menu PDF.** `menu_templates/default` (Jinja2, CSS, a pagination script and assets) becomes one self-contained HTML page, printed to PDF by headless Chromium (Playwright). The in-app preview is the same page in a sandboxed frame. To change the design, edit that folder; it needs no rebuild. See its [DESIGN.md](menu_templates/default/DESIGN.md).
- **Invoices.** `uploaded → extracted → reviewed → confirmed`, or `failed` (can be read again or filled in by hand). The original file and the AI's raw output are kept. Confirming is one transaction: it creates the supplier and new wines and adds `wine_costs` and `received` movements. A confirmed invoice can't be changed, and the same number from the same supplier can't be received twice. Emailed invoices are taken in by a separate process (`app/mailbox.py`) that only reads the mailbox over IMAP.
- **AI.** Behind the `InvoiceAI` interface (`app/ai/client.py`). It only copies what is printed; all arithmetic (VAT, totals, suggested prices) is in `app/services/invoice_math.py`. Costs are stored per bottle before VAT. A general discount on an invoice is flagged but not spread over the wines.
- **Matching lines to wines** (`app/services/wine_matching.py`): first what a person confirmed for the same text from that supplier, then similar text, then the AI.
- **Stock rules** (`app/services/stock.py`). A wine's stock is unknown until its first delivery or count. A sale takes bottles out only if it happened after them, so importing old sales doesn't spoil a count. A count is an `adjustment` that brings the ledger to the counted number. Deleting sales adds opposite movements, except where a later count already settled the stock.
- **Glasses** count as 1/5 of a 750 ml bottle (`GLASSES_PER_BOTTLE`), and in proportion for other sizes.
- **Sales import** (`app/services/sales_file.py`) finds the table under any title lines, and reads UTF-8, UTF-16 and Hebrew Windows files with commas, semicolons or tabs. Dates are day first. Sales without a time count as 22:00. The browser sends the file with each step; nothing is stored until the last one, and the same file can't be imported twice.
- **Days of stock** = stock / average daily sales in the period, counting only days since the first recorded sale.
- **Page formats.** A5 booklet pages in fold order (default, like the restaurant's own file), the same booklet as A4 landscape spreads, plain A4, or a custom size. Booklets have a multiple of 4 pages and no empty ones: the lines open up to fill them. Text shrinks by up to 10% only if that saves pages.
- **Files** are kept behind `app/core/storage.py` (a Docker volume for now), so they can move to S3. Every PDF stays in the history (`generated_menus`).
- **Time.** Timestamps are stored as UTC `timestamptz`; shown as DD/MM/YYYY in Asia/Jerusalem.
- **UI text** lives in `frontend/src/i18n/he.ts`.

## Repo layout

```
backend/
  app/
    ai/         # AI client behind an interface, prompts, output schemas
    api/        # routers: auth, users, wines, suppliers, listings (sold-out), menu, invoices, sales, stock
    core/       # settings, db + tenant scoping, security, time helpers
    models/     # SQLAlchemy models (all SPEC §4 tables)
    pdf/        # HTML to PDF with headless Chromium
    schemas/    # Pydantic request/response models
    seed/       # `python -m app.seed` + menu.json (the restaurant's wine menu)
  alembic/      # migrations
  tests/
  fixtures/     # made-up sample invoices and POS export
frontend/
  src/          # api/, components/, pages/, i18n/, lib/
menu_templates/
  default/      # menu PDF template: HTML, CSS, script, logo, fonts
docker-compose.yml
.env.example
```

## Seed data

`backend/app/seed/menu.json` holds 114 wines transcribed from two printed menus: the first short one and the December 2026 booklet. Where a wine is in both, the price is the booklet's. One wine has no printed price, so it isn't on the menu until it gets one. The menus have no costs, stock, suppliers or glass prices, so those start empty. A wine whose vintage isn't printed is stored without one.
