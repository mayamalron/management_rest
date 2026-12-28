# Wine Program Manager

Module 1 of an AI restaurant-management platform: a Hebrew (RTL), mobile-friendly web app for a restaurant sommelier to manage the wine program — supplier invoices, stock, sold-out wines, a print-ready wine list, sales, and pricing.

See [SPEC.md](SPEC.md) for the full product & technical spec.

## Status

| Phase | Scope | Status |
|---|---|---|
| 1 | Foundation: Docker, FastAPI, Postgres, Alembic, auth, RTL app shell, seed | ✅ Done (in review) |
| 2 | Wines, suppliers, menu listings CRUD; sold-out flow | Not started |
| 3 | Menu PDF generation | Not started |
| 4 | Invoice upload → AI extraction → review → confirm | Not started |
| 5 | Sales & stock dashboard | Not started |
| 6 | Pricing assistant | Not started |

## Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 (typed ORM), Alembic, Pydantic v2, pytest. Dependencies managed with [uv](https://docs.astral.sh/uv/).
- **Database:** PostgreSQL 16.
- **Frontend:** React + TypeScript + Vite, TanStack Query, React Router, Tailwind CSS v4 (RTL via logical utilities), Heebo font.
- **Infra:** Docker Compose (`db`, `api`, `web`).

## Run it locally

Requirements: Docker Desktop.

```bash
cp .env.example .env          # then edit: set passwords and a long random JWT_SECRET
docker compose up -d --build  # starts db, api (runs migrations on start) and web
docker compose exec api python -m app.seed   # restaurant, owner user, 64 wines, menu
```

- App: http://localhost:5173 — log in with `SEED_OWNER_EMAIL` / `SEED_OWNER_PASSWORD` from your `.env`.
- API docs (Swagger): http://localhost:8000/docs
- Re-create the demo data: `docker compose exec api python -m app.seed --reset`

## Tests & checks

```bash
docker compose exec api pytest                 # backend (uses the wine_test database, auto-created)
docker compose exec api ruff check .           # backend lint
docker compose exec web npm test               # frontend unit/component tests
docker compose exec web npm run typecheck
docker compose exec web npm run lint
```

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
- **Cost history** (`wine_costs`) and **stock** (`stock_movements`, stock = sum of deltas) are append-only ledgers.
- **Time.** Timestamps are stored as UTC `timestamptz`; shown as DD/MM/YYYY in Asia/Jerusalem.
- **UI text** lives in `frontend/src/i18n/he.ts`.

## Repo layout

```
backend/
  app/
    api/        # routers: auth, users, wines
    core/       # settings, db + tenant scoping, security, time helpers
    models/     # SQLAlchemy models (all SPEC §4 tables)
    schemas/    # Pydantic request/response models
    seed/       # `python -m app.seed` + menu.json (the restaurant's wine menu)
  alembic/      # migrations
  tests/
  fixtures/     # anonymized sample invoices (phase 4)
frontend/
  src/          # api/, components/, pages/, i18n/, lib/
menu_templates/
  default/      # menu PDF template (phase 3)
docker-compose.yml
.env.example
```

## Seed data

`backend/app/seed/menu.json` holds the restaurant's short rotating wine menu (64 wines), transcribed from the printed menu. The menu has no costs, stock, suppliers or glass prices, so those start empty. A wine whose vintage isn't printed is stored without one.
