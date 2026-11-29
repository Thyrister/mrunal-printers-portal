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
| `docker-compose.yml`, `.env.example` | Local stack: Postgres + migrations + backend + frontend dev server |

Backend code is layered: `app/api` (HTTP routers, one commit per request),
`app/services` (use cases; flush only), `app/domain` (pure rules: production
chain, pricing, invoicing, permissions) and `app/models` (SQLAlchemy tables).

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
cp .env.example .env           # then edit the values below
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

`backend/.env.example` documents every setting. The important ones:

- `DATABASE_URL` — e.g. `postgresql+asyncpg://user:password@localhost:5432/mrunal_printers`
- `SECRET_KEY` — `openssl rand -hex 32`; signs login tokens. Required when
  `ENVIRONMENT=production` (the API refuses to start without it)
- `BACKEND_CORS_ORIGINS` — JSON list of the frontend's origin(s)
- `FIRST_ADMIN_EMAIL` / `FIRST_ADMIN_PASSWORD` — first admin, created only if a password is set

API docs are served at `/docs` when `ENVIRONMENT` is not `production`.

Tests need a throwaway database whose name ends in `_test` (they refuse to run
otherwise):

```bash
createdb mrunal_test
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/mrunal_test alembic upgrade head
pip install -r requirements-dev.txt && pytest
```

### Deploying

The backend image runs gunicorn with uvicorn workers (`gunicorn.conf.py`;
`WEB_CONCURRENCY` sets the worker count). Run migrations as a separate release
step before starting the new version, never from the web workers:

```bash
alembic upgrade head            # release step
gunicorn app.main:app -c gunicorn.conf.py
```

- Several workers or instances are safe: order/job/invoice numbers come from
  database sequences and counters, edits use optimistic locking (409 on a
  conflicting save), and startup seeding and the overdue-job check take a
  Postgres advisory lock so only one worker runs them.
- Set `RATE_LIMIT_STORAGE_URI=redis://...` so login rate limits are shared.
- Attachments are stored on local disk under `UPLOAD_DIR`; mount a persistent
  volume there. They are served only through the signed-in download endpoint.
- `LOG_FORMAT=json` gives one JSON log line per request with a request id
  (also returned as the `X-Request-ID` header).
- Back up before migrating, e.g. `pg_dump -Fc mrunal_printers > backup.dump`
  (`scripts/backup_db.sh` is the cron script used on the original server).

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
| `operator` | Job Cards and Settings only, limited to their production stages (below) |

### Production stages

An operator is assigned production stages (printing, UV, lamination, ... transport)
under **Settings → User Management**. On **Job Cards** (shown as "My Job Cards") they get a
list of the job cards currently waiting on their stages, one tab per stage with a count.
They can open and update only those, and only that stage's own fields; the rest of the job
card (party details, cutting, materials) is read-only. When they complete their stage the job
card moves to the next stage and leaves their list. An operator with no stages sees nothing.
Overall job status (start, cancel, deliver) and billing stay with admins and managers.
Admins and managers see every job card and can filter by stage.

## Notes

- **Stock** changes only through the stock ledger (`stock_movements`): every
  purchase, receipt, sale, job issue/return and adjustment writes a row with
  the balance after it. Stock cannot go negative. Each material's history is
  under **Inventory → Stock History**.
- **Invoices** are issued from **Billing**. Issuing freezes the invoice (later
  order edits do not change it) and numbers it `MP/<financial year>/NNNN`
  (for example `MP/2026-27/0001`), with no gaps, restarting each April. Sales
  orders that existed before stored invoices keep their old `MP-INV-NNNN`
  number when first issued. Until issued, PDFs are marked Proforma. Admins can
  cancel an issued invoice; its number stays used and re-issuing gets a new one.
- Deleting a customer or supplier hides it but keeps it for existing orders.
  Deleting a user deactivates them; admins can reactivate them in Settings.

- Purchase orders contain inventory items only; each line uses the material's
  own stock unit, and receiving an order adds to that material's stock.
- The `products` and `supplier_products` tables remain in the database only
  because older order lines reference them; the app no longer uses them.
- `backend/uploads/` holds order attachments and is not in git.
