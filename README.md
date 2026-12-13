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
| `start-windows.ps1` / `.bat`, `stop-windows.ps1` / `.bat` | One-step setup and start on Windows (see below) |

Backend code is layered: `app/api` (HTTP routers, one commit per request),
`app/services` (use cases; flush only), `app/domain` (pure rules: production
chain, pricing, invoicing, permissions) and `app/models` (SQLAlchemy tables).

## Running on Windows

Install these once (each is a normal installer; `winget` commands shown):

| Needs | Version | Install |
|---|---|---|
| Python | 3.11 or 3.12 (**not** 3.13+) | `winget install Python.Python.3.12`, tick "Add python.exe to PATH" |
| Node.js | 20 or newer | `winget install OpenJS.NodeJS.LTS` |
| PostgreSQL | 14 or newer | <https://www.postgresql.org/download/windows/>; remember the password you set for the `postgres` user |

Then download the code (**Code → Download ZIP** on GitHub, or `git clone`),
unzip it, and double-click **`start-windows.bat`** (or in PowerShell:
`powershell -ExecutionPolicy Bypass -File .\start-windows.ps1`).

The first run takes a few minutes. It creates the Python environment and
installs the packages, asks once for the PostgreSQL `postgres` password to create
the application's database user and database, writes `backend\.env` with a
generated secret key, database password and first-admin password (shown on
screen and kept in that file), runs the database migrations, installs the
frontend packages, then starts the backend (<http://localhost:8000>) and the
frontend (<http://localhost:5173>) in two windows and opens the browser. Sign in
as `admin@mrunalprinters.com` with the generated password, and change it under
**Settings**.

Later runs skip the setup and start in seconds. To stop, close the two
"Mrunal" windows or run `stop-windows.bat`. Useful switches:
`-PgAdminPassword`, `-PgHost`, `-PgPort`, `-NoBrowser`, `-SetupOnly`.

Notes:

* A fresh database starts with the standard dropdown lists (job descriptions,
  punching, pasting, HSL coating, paper type, plate type, printing, sizes) and
  the cost calculator rates; customers, suppliers and inventory start empty.
  To bring over existing data, restore a data-only dump into the migrated
  database (after the first start), e.g.
  `"C:\Program Files\PostgreSQL\16\bin\pg_restore.exe" -U postgres -d mrunal_printers -a --no-owner reference_data.dump`
  (made on the source machine with `pg_dump -Fc --data-only --no-owner -t customers -t suppliers
  -t supplier_products -t supplier_materials -t inventory_items -t products mrunal_printers`).
  Never commit such a dump: it holds customer data.
* This runs the development servers, which is right for testing. For production
  use the Docker/gunicorn setup in "Deploying" below.
* Back up with `pg_dump -Fc mrunal_printers > backup.dump` (`pg_dump.exe` is in the
  PostgreSQL `bin` folder).
* If the script stops with a message, fix what it says and run it again; it
  continues where it left off.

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

Requires Python 3.11 (3.12 also works; the pinned packages have no builds for 3.13+).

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
  conflicting save), and startup seeding and each scheduled notification job
  (overdue orders, day-end reminders) take a Postgres advisory lock so only
  one worker runs them.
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

## Roles and permissions

What each role can do is a set of permissions, which an admin edits in
**Settings → Access Control** (a tick-box matrix, saved per role, with a
"Defaults" button). Changes apply to signed-in users within a minute and are
written to the activity log.

| Role | Default access |
|---|---|
| `super_admin`, `admin` | Everything. Fixed: this cannot be edited, so nobody can lock themselves out. Settings and user management are admin-only. |
| `manager` | Customers, suppliers, sales and purchase orders, every job card and inventory, **without any money**: no dashboard, billing, cost calculator or activity logs, and no order values, rates, taxes, payments or stock costs. Cannot cancel or delete records. |
| `operator` | Only the job cards waiting at their assigned production stages. |

Permissions (each "manage" includes its "view"): dashboard, customers, orders,
suppliers, job cards (see every / manage), inventory, financials (view / edit
prices and payments), billing (view / issue invoices), cost calculator,
activity logs, work reports, and cancel/delete records.

Without **Financials: view** the API leaves out every price, value, tax and
payment (they come back empty), and the screens hide them. Without
**Financials: edit**, order edits keep the existing prices, tax and billing
choice; a new order is saved unpriced for an admin to fill in before it is
invoiced or a purchase order is placed.

### Enquiries, stage routes and delivery

* **Enquiries.** On a sales order list, **New Order** and **Enquiry** are separate
  buttons for the same form. An enquiry is stage 0: it is listed under
  **Sales → Enquiries** (not under Sales Orders, billing or the dashboard totals)
  until **Convert to Order** turns it into a draft order, which is then confirmed
  as usual. A new order starts with Order Received Date = today and
  To Deliver By = 10 days later.
* **Stage routes.** A job whose description contains "carton" goes through
  Printing, Punching, Pasting, Packing, Transport. One containing "blister" goes
  through Printing, Punching, Lamination, Slitting, Coating, Final Cutting
  (the "cutting" step), Packing, Transport. Other jobs follow the choices on
  the order, and only show Slitting once it has been started. Slitting takes
  quantity in, wastage and net quantity, like every other stage. A stage is set to
  **In Progress** or **Completed**.
* **Order form and job description.** The sales order / enquiry form asks for
  Surface and Finishing, Punching and Pasting for every job, and HSL Coating
  for a blister card. A blister card has no Pasting stage, so it does not ask
  for Pasting (and none is saved); instead it asks for Slitting, whose options
  are managed under **Settings → Dropdown Options → Slitting** (until some are
  added, only "None of the above" is offered).
* **Delivery.** When Transport is completed the job card is Printed and appears
  under **Sales → Delivery** until **Mark Delivered** is pressed.
* Order and job card lists run oldest registration date first.
* **Google Form search** takes a phone number, customer name or company name.
  Name search through the sheet needs `google-forms-bridge/Code.gs` re-deployed
  (Apps Script: Deploy, Manage deployments, edit, New version). Without it,
  customers on file are still found by name and looked up by their phone number.

### Production stages

Users are assigned production stages (printing, UV, lamination, ... transport)
under **Settings → User Management**. A user without **See every job card** gets
**Job Cards** (shown as "My Job Cards") as a list of the cards currently waiting
on their stages, one tab per stage with a count. They can open and update only
those, and only that stage's own fields; the rest of the job card (party
details, cutting, materials) is read-only unless they also hold **Manage job
cards**. When they complete their stage the card moves to the next stage and
leaves their list. Someone with no stages sees nothing. They can also read the
order behind a job card they may open, but not other orders.

Every stage has a **Remarks** box for its operator, saved with the job card.
Quantities and wastage are entered in the stage as before; material
consumption is not (see below).

### Day-end inputs and notifications

Material used (printing ink C/M/Y/K and special inks in Kg; Gloss/Matt UV and
Drip, OGR, Chemical and Thinner in Ltr; lamination Film and Gum in Kg) is
entered once a day instead of in the stage tabs:

* **My Work → Day-End Inputs** appears in the sidebar (with a count) only for
  someone who has worked on a stage that takes material and has not handed
  that day in; it lists the job card stages that person worked on that day
  (started, saved, completed or reopened it themselves; stages with no
  material, such as punching or packing, are left out), with an amount box
  for each material that stage uses. Everyone else does not see it. OGR shows only on jobs
  with OGR ticked; Thinner only for solvent based coating. **Hand in my day**
  saves it; it can be corrected later and past days can be opened with the
  date picker. Only your own work is accepted.
* Each person's amounts are kept per day, job card and stage
  (`daily_stage_inputs`). The job card's consumption fields show the total
  over all days and people, and the change is in its update log. Work reports
  count material on the day it was entered; stages finished before day-end
  inputs existed keep the figures typed in at completion.
* **The notification service** (`app/services/notifier.py`) wakes every
  `NOTIFIER_INTERVAL_MINUTES` (default 5) in each worker and runs the jobs
  that are due, each under its own advisory lock: overdue orders (admins,
  every `OVERDUE_CHECK_INTERVAL_MINUTES`) and day-end reminders. After the
  closing time (**Settings → Working Day**, default 7:00 PM in
  `BUSINESS_TIMEZONE`) everyone who worked on production that day gets one
  "Day-end inputs" notification linking to that day's form; it is marked read
  when they hand the day in (`operator_days` tracks this). To add another
  scheduled notification, write a job function and add a `ScheduledJob`.
* **My Work → Notifications** lists your notifications (all / unread, mark
  read, open the link); the bell in the header shows the same with a count.

Upgrading: migration 042 adds the remarks columns, `daily_stage_inputs` and
`operator_days`. Existing job cards keep their typed material figures until
day-end amounts are entered for that stage.

Upgrading: migration 039 adds `role_permissions`. Existing managers lose the
dashboard, billing, cost calculator, activity logs and money views until an
admin grants them back.

## Work reports

**Tools → Work Reports** (permission **View work reports**, admins only by
default) shows what each person did in a day, ISO week, month or
financial-year quarter: job cards worked on, stages completed, stages later
reopened (rework), sheets in, net output, wastage, time per stage, sheets per
hour, active days, office actions, and the raw material each operator used
(ink, UV, film, gum, chemical, thinner) from their day-end inputs. Click a person for
their stage breakdown, material totals, jobs, day-by-day chart and every
entry. The table can be downloaded as CSV.

How it works:

- **Work ledger.** Every job card save that starts, changes, completes or
  reopens a stage adds rows to `stage_work_entries`, in the same database
  transaction and under the same row lock as the save itself. A row records
  who, which stage, the sheet counts and materials at that moment, and the
  time since the stage started. Rows are never edited; they keep a copy of the
  user's name and role.
- **Reports read only the ledger and the activity log**, never the live job
  cards, so they cannot slow down or block production, and the job card code
  does not depend on reporting.
- **Counting rules.** A completed stage counts in the period it was completed.
  If it is reopened later, that completion becomes rework and the replacement
  completion carries the sheets and materials, so nothing is counted twice.
  Saves the system makes for someone (the next stage starting) are not counted
  as their activity. Material amounts are read from the number typed ("2.5",
  "2.5 kg"); entries without a number are shown as unreadable.
- **Time zone.** Days are cut at midnight in `BUSINESS_TIMEZONE`
  (default `Asia/Kolkata`).

Upgrading: migration 040 creates `stage_work_entries` and fills it from the
existing job card history (`print_job_update_log`, marked `backfill`). Stage
times for older work are mostly unknown.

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
