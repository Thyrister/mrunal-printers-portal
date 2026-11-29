# Mrunal Printers — Business Portal

Web portal for Mrunal Printers: customers, suppliers, sales and purchase
orders, print jobs (job cards through every production section), raw
materials, billing/GST invoices, cost calculator and activity logs.

## Repository layout

| Path | What it is |
|---|---|
| `backend/` | FastAPI + SQLAlchemy (async) + PostgreSQL API, Alembic migrations |
| `frontend/` | React 18 + TypeScript + Vite + Ant Design web app |
| `google-forms-bridge/` | Apps Script that reads the Google Form response sheet |
| `docker-compose.yml`, `.env.example` | Local stack: Postgres + backend + frontend dev server |

## 1. Database

Requires PostgreSQL 14 or newer. Schema comes only from Alembic; there is no
SQL dump in this repo.

```bash
createdb mrunal_printers
cd backend && alembic upgrade head
```

The API creates the first admin from `FIRST_ADMIN_EMAIL` and
`FIRST_ADMIN_PASSWORD` on startup. Sign in and change that password under
**Settings → Change Password**.

## 2. Backend

Requires Python 3.11.

```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env        # then edit the values below
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Key settings in `backend/.env`:

- `DATABASE_URL` — e.g. `postgresql+asyncpg://user:password@localhost:5432/mrunal_printers`
- `SECRET_KEY` — generate with `openssl rand -hex 32`; signs login tokens
- `BACKEND_CORS_ORIGINS` — JSON list of the frontend's origin(s)
- `FLOW_PROTOTYPE_ENABLED` — `true`/`false`, see *Order Flow prototype* below

PDF generation (invoices, job cards) needs the WeasyPrint system libraries
(Pango); `backend/Dockerfile` lists them. API docs are served at `/docs` when
`ENVIRONMENT` is not `production`.

## 3. Frontend

Requires Node 20.

```bash
cd frontend
npm install
cp .env.example .env.development.local   # set VITE_API_URL=/api
npm run dev                               # http://localhost:5173, proxies /api to :8000
```

Production build:

```bash
cp .env.example .env    # set VITE_API_URL to the public API URL, e.g. https://api.example.com/api
npm run build           # output in frontend/dist — serve as a static site with SPA fallback
```

`frontend/nginx.conf` is a ready-made config for serving `dist/` with the
`/api` proxy and SPA fallback.

## Roles

| Role | Access |
|---|---|
| `super_admin`, `admin` | Everything, including Cost Calculator, Activity Logs and user management |
| `manager` | Everything except Cost Calculator and Activity Logs |
| `operator` | Print Jobs and Settings only |

## Order Flow prototype

`/flow` (frontend) and `/api/flow` (backend) hold a prototype of a
Sales → Production Planning → Purchasing workflow. It is **deliberately
unauthenticated**: departments are simulated with a role switcher, not real
logins. It uses its own tables but the real raw-material stock, and it creates
real orders and print jobs.

The backend serves it unless `FLOW_PROTOTYPE_ENABLED=false` (the code
defaults to `true`; `.env.example` sets `false`). The frontend includes it only
when built with `VITE_FLOW_PROTOTYPE=true`. Add authentication
before enabling it anywhere public.

## Notes

- Purchase orders contain inventory items only; each line uses the material's
  own stock unit, and receiving an order adds to that material's stock.
- The `products` and `supplier_products` tables remain in the database only
  because older order lines reference them; the app no longer uses them.
- `backend/uploads/` holds order attachments and is not in git.
