# SolarAIM

SolarAIM watches every PV string of a solar plant. Every 10 minutes it reads string currents, inverter status, plant power and irradiance from the data source. It compares each string's current with a learned baseline for the same irradiance, hour and month. When a string stays too low, too high or at zero for two cycles in a row, it raises an alert. Operators see the plant on a web dashboard. They can acknowledge and resolve alerts, plan maintenance, and choose which strings are monitored.

Until the real Huawei FusionSolar Northbound API is connected, the data comes from `mock-fusionsolar`. It replays downloaded FusionSolar xlsx reports against a simulated clock.

## Features

- **Overview**: power, yield, irradiance and temperatures with change vs yesterday, active alarms, the lowest strings, a string matrix, and yield by day, month or year. When it is dark, the Overview shows the last daylight cycle.
- **Heatmap**: every string on one screen, coloured by actual ÷ expected current. A 252-string plant (9 × 28) fits at 1366×768.
- **String detail**: current, expected current, voltage and irradiance over 6 h to 7 d, with each cycle's evaluation.
- **Detection**: a learned baseline per string, irradiance bucket, hour and month. Low, high and zero current is flagged after one cycle and becomes an alert after two in a row. Recovery is detected.
- **Alerts**: acknowledge, resolve with a note, bulk acknowledge, and a detail drawer with the evaluation timeline. Alerts can be grouped by string and type (count, first and last seen). An alert can be **shelved for 2 h**, which is role-gated, audited, and lifts on its own.
- **Notifications**: email for each confirmed alert, or an **hourly digest**. Failed sends are retried, and there is a delivery history.
- **Performance**: daily performance ratio, kWh lost per low string, LKR lost at the configured tariff, and week reports as CSV and PDF.
- **Maintenance**: tasks linked to plant, inverter, string or panel, with due dates and overdue marking.
- **Administration**: users and roles (Administrator, Operator, Viewer), settings, ingestion runs and asset mapping. Changes are written to the audit log.
- **PWA**: installable. Each page is its own lazily loaded chunk, all chunks are precached, and a warm session opens offline from cached data with writes disabled.
- **Light and dark** themes.

## Screenshots

Dev data at 1366×768. More shots per change are in [docs/evidence/ops-polish/](docs/evidence/ops-polish/index.md).

| | |
|---|---|
| ![Overview](docs/screenshots/overview.png) Overview | ![Overview, dark](docs/screenshots/overview-dark.png) Overview, dark |
| ![Heatmap](docs/screenshots/heatmap.png) Heatmap | ![String detail](docs/screenshots/string-detail.png) String detail |
| ![Alerts grouped](docs/screenshots/alerts-grouped.png) Alerts grouped by string and type | ![Alert drawer](docs/screenshots/alert-drawer.png) Alert drawer, shelved |
| ![Reports](docs/screenshots/reports.png) Reports: PR, kWh and LKR lost | ![Maintenance](docs/screenshots/maintenance.png) Maintenance |
| ![Settings](docs/screenshots/settings.png) Settings | |

## Architecture

```text
 mock-fusionsolar (FastAPI, :8001)          Huawei FusionSolar Northbound API
   replays xlsx reports                       (SOURCE_ADAPTER=northbound, ADR-0008)
            \                                      /
             \  SOURCE_ADAPTER=mock               /
              v                                  v
        backend (FastAPI, sync SQLAlchemy, :8000)
          ingestion cycle -> baselines -> detection -> alerts -> email
          REST API /api/v1 (JWT, role permissions), health /health/*
              |                                  |
              v                                  v
      solaraim_app (PostgreSQL)        solaraim_telemetry (TimescaleDB)
      assets, users, alerts,           string / inverter / environment /
      baselines, configuration         plant readings (hypertables)
              ^
              |  HTTP + bearer token
        frontend (React + Vite + Mantine, :5173)
          dashboard PWA, offline cache of GET /api/v1
```

| Folder | What it is | Read more |
|---|---|---|
| `backend/` | API, CLI, scheduler, detection | [backend/README.md](backend/README.md), [docs/api.md](docs/api.md) |
| `mock-fusionsolar/` | Replay data source and control page | [mock-fusionsolar/README.md](mock-fusionsolar/README.md) |
| `frontend/` | Operator dashboard | [frontend/README.md](frontend/README.md), [docs/user-guide/dashboard.md](docs/user-guide/dashboard.md) |
| `infra/` | Docker Compose for TimescaleDB and the mock (local run) | `infra/docker-compose.yml` |
| `docker-compose.yml` | Full stack in Docker: database, mock, backend, frontend | [Run with Docker](#run-with-docker) |
| `docs/` | API reference, user guides, decisions, evidence | see [Further reading](#further-reading) |

## Run with Docker

This starts the whole system (TimescaleDB, the mock source, the backend and the dashboard) with Docker only. You do not need Python, uv, Node or a local PostgreSQL. It is an addition: the local run described in sections 1 to 11 is unchanged and keeps using `infra/docker-compose.yml`, `localhost` database URLs, ports 5433, 8000, 8001 and 5173.

You need Docker Desktop (Windows/macOS) or Docker Engine with Compose v2 (Linux), and about 2 GB of free memory.

```bash
# Linux / macOS
cp .env.docker.example .env
# edit .env: set JWT_SECRET (openssl rand -hex 32) and SEED_MASTER_PASSWORD
docker compose up --build
```

```powershell
# Windows PowerShell
Copy-Item .env.docker.example .env
# edit .env: set JWT_SECRET (any long random string) and SEED_MASTER_PASSWORD
docker compose up --build
```

Open <http://localhost:8080> and sign in as `master` with `SEED_MASTER_PASSWORD`. The first start takes a few minutes while the images build. The backend waits for the database, runs the migrations, and seeds the plant and the `master` user when `SEED_MASTER_PASSWORD` is set (repeating this is safe). `JWT_SECRET` is required; Compose refuses to start without it, and it is never stored in an image.

| Service | Host address | Notes |
|---|---|---|
| Dashboard | `http://localhost:8080` (`WEB_PORT`) | nginx serves the built app and forwards `/api` and `/health` to the backend, so the browser uses one origin |
| API (optional) | `http://127.0.0.1:8010` (`API_PORT`) | `/docs`, `curl` |
| Mock source (optional) | `http://127.0.0.1:8011` (`MOCK_PORT`) | replay control page |
| Database (optional) | `127.0.0.1:5434` (`POSTGRES_PORT`) | user and password `solaraim`; the port avoids 5432 (native PostgreSQL) and the default of the local run. Set `POSTGRES_PORT=5433` only when `infra-db-1` is stopped |

The database lives in the named volume `solaraim-stack_db_data`. `docker compose down` keeps it. `docker compose down -v` deletes all plant data, users and baselines. The stack uses its own project name, so it never touches `infra-db-1` or the `infra_db_data` volume.

### Load the first data

The dashboard is empty until data is ingested. With the stack running:

```bash
docker compose exec backend python -m app.cli sync-assets
docker compose exec backend python -m app.cli backfill --days 7
docker compose exec backend python -m app.cli rebuild-baselines
```

The mock replays the reports in `mock-fusionsolar/reports` (bind-mounted read-only; the image itself has none). To replay a larger export, set `MOCK_REPORTS_DIR` in `.env` to that folder. `SCHEDULER_ENABLED=true` in `.env` turns on the backend's scheduled cycles and the nightly baseline rebuild; it is off by default, as in the local run.

Useful commands: `docker compose logs -f backend`, `docker compose ps`, `docker compose down`. After a `git pull`, run `docker compose up --build -d` again. The compose file is meant for running and demonstrating; keep using `npm run dev` and `uv run uvicorn --reload` for day-to-day coding. Do not expose it on a network as it is: there is no TLS, and login attempts are not rate limited.

## 1. Prerequisites

| Tool | Version | Why |
|---|---|---|
| Git | any recent | clone the repository |
| Docker Desktop (Windows/macOS) or Docker Engine + Compose v2 (Linux) | Compose v2 (`docker compose`) | runs TimescaleDB (`timescale/timescaledb:2.17.2-pg16`) |
| Python | 3.12 or newer | backend and mock (`requires-python = ">=3.12"`) |
| [uv](https://docs.astral.sh/uv/) | current | installs Python packages and runs every Python command |
| Node.js | **24** (24.20.0 was used) | frontend. Vitest fails on Node 20. |
| npm | ships with Node | frontend package manager |

Install uv:

```powershell
# Windows PowerShell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

```bash
# Linux / macOS
curl -LsSf https://astral.sh/uv/install.sh | sh
```

uv downloads Python 3.12 by itself when no matching Python is installed. Check the tools with `git --version`, `docker compose version`, `uv --version`, and `node --version` (it should print `v24.x`).

## 2. Clone

```bash
git clone https://github.com/sda2003/SolarAIM.git
cd SolarAIM
```

All commands below start from this repository root unless a step says `cd`.

## 3. Choose the database port

Compose publishes TimescaleDB on host port **5432** unless `POSTGRES_PORT` is set. If PostgreSQL is already installed on your machine, it usually holds 5432, and the backend would talk to the wrong server. Use **5433** in that case.

Check whether 5432 is taken:

```powershell
# Windows PowerShell
netstat -ano | findstr :5432
```

```bash
# Linux / macOS
lsof -iTCP:5432 -sTCP:LISTEN   # or: ss -ltnp | grep 5432
```

To use 5433, create `infra/.env` with one line. Compose reads this file, and so do the backend tests (`backend/tests/conftest.py`):

```text
POSTGRES_PORT=5433
```

The rest of this guide uses 5433. Use 5432 everywhere instead if that port is free.

## 4. Environment files

Two `.env.example` files are committed. `.env` files are git-ignored. Never commit real secrets.

```powershell
# Windows PowerShell
Copy-Item backend\.env.example backend\.env
Copy-Item mock-fusionsolar\.env.example mock-fusionsolar\.env
```

```bash
# Linux / macOS
cp backend/.env.example backend/.env
cp mock-fusionsolar/.env.example mock-fusionsolar/.env
```

Edit `backend/.env`:

1. Put your database port in **both** URLs:

   ```text
   APPLICATION_DATABASE_URL=postgresql+psycopg://solaraim:solaraim@localhost:5433/solaraim_app
   TELEMETRY_DATABASE_URL=postgresql+psycopg://solaraim:solaraim@localhost:5433/solaraim_telemetry
   ```

2. Replace `JWT_SECRET=change-me` with a long random value. One way that works on every OS:

   ```bash
   uv run --no-project python -c "import secrets; print(secrets.token_hex(32))"
   ```

3. Keep `SOURCE_ADAPTER=mock` and `SOURCE_BASE_URL=http://127.0.0.1:8001` for the mock.
4. `SCHEDULER_ENABLED=false` means nothing runs by itself. Set it to `true` to run an ingestion cycle every `CYCLE_INTERVAL_MINUTES` (10) and the nightly baseline rebuild. See step 9.

`SEED_MASTER_PASSWORD` (for `seed`) and `CREATE_USER_PASSWORD` (for `create-user`) are read from the shell environment only. Do not put them in a file. Every variable is described in [backend/README.md](backend/README.md#environment). The mock's variables (`REPORTS_DIR`, `PLANT_TIMEZONE`, `DEFAULT_CLOCK_SPEED`, `REPLAY_START`) are in [mock-fusionsolar/README.md](mock-fusionsolar/README.md#environment).

## 5. Start the database

```bash
docker compose -f infra/docker-compose.yml up -d db
docker compose -f infra/docker-compose.yml ps
```

Without `infra/.env` you can pass the port for one command:

```powershell
# Windows PowerShell
$env:POSTGRES_PORT = "5433"; docker compose -f infra/docker-compose.yml up -d db
```

```bash
# Linux / macOS
POSTGRES_PORT=5433 docker compose -f infra/docker-compose.yml up -d db
```

The container is named `infra-db-1`. On the first start, `infra/postgres/init.sql` creates `solaraim_app`, `solaraim_telemetry`, `solaraim_app_test` and `solaraim_telemetry_test` (user and password `solaraim`). The data lives in the `db_data` volume and survives restarts.

Later you can start the existing container with `docker start infra-db-1`. Be careful: `docker compose ... up` without `POSTGRES_PORT` (and without `infra/.env`) recreates the container on 5432.

## 6. Install, migrate, seed

```powershell
# Windows PowerShell
cd backend
uv sync
uv run python -m app.cli migrate
$env:SEED_MASTER_PASSWORD = "choose-a-password"
uv run python -m app.cli seed
cd ..\mock-fusionsolar
uv sync
cd ..\frontend
npm ci
cd ..
```

```bash
# Linux / macOS
cd backend
uv sync
uv run python -m app.cli migrate
SEED_MASTER_PASSWORD='choose-a-password' uv run python -m app.cli seed
cd ../mock-fusionsolar && uv sync
cd ../frontend && npm ci
cd ..
```

- `migrate` upgrades both databases (Alembic `alembic.app.ini` and `alembic.telemetry.ini`).
- `seed` is idempotent. It creates the demo plant `vallibel-dolahena-plant-1` (timezone `Asia/Colombo`), its inverters and strings, the fixed roles, and the Administrator account **`master`** with `SEED_MASTER_PASSWORD`. A first run prints `plants_created=1 inverters_created=2 strings_created=56 panels_created=112 users_created=1`. A second run prints zeros and does not change the master password.

Add more accounts later from **Users** in the dashboard, or with the CLI (this one is always an Administrator):

```powershell
# Windows PowerShell, from backend/
$env:CREATE_USER_PASSWORD = "choose-a-password"
uv run python -m app.cli create-user --username alice --email alice@example.com
```

```bash
# Linux / macOS, from backend/
CREATE_USER_PASSWORD='choose-a-password' uv run python -m app.cli create-user --username alice --email alice@example.com
```

## 7. Start the three processes

Use one terminal for each. Leave them running.

| Process | Folder | Command | Port |
|---|---|---|---|
| Mock data source | `mock-fusionsolar/` | `uv run uvicorn mock_fusionsolar.main:app --host 127.0.0.1 --port 8001` | 8001 |
| Backend API | `backend/` | `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000` | 8000 |
| Frontend | `frontend/` | `npm run dev` | 5173 (fixed, `strictPort`) |

Add `--reload` to the backend command while you edit Python code. The frontend calls `VITE_API_BASE_URL`, default `http://127.0.0.1:8000`. The mock can also run in Docker: `docker compose -f infra/docker-compose.yml up -d mock-fusionsolar`.

After `git pull`, **restart the backend**. A backend process started from older code does not have the newer routes, and the dashboard then reports them as missing (see [Troubleshooting](#troubleshooting)).

## 8. Load the first data

With the mock and the backend's `.env` in place, from `backend/`:

```bash
uv run python -m app.cli sync-assets
uv run python -m app.cli backfill --days 7
uv run python -m app.cli rebuild-baselines
```

- `sync-assets` matches the mock's devices to the seeded assets and prints `created`, `updated` and `unchanged`.
- `backfill --days N` stores the last N plant-local days up to the mock's current time. `backfill --from 2026-09-28 --to 2026-09-29` takes a half-open date range instead. Backfill only stores readings. It does not evaluate or raise alerts.
- `rebuild-baselines` learns the expected current per string, irradiance bucket, hour and month from the stored readings. Run it again after a large backfill. Detection needs it.
- `run-cycle --window-start 2026-09-28T09:50:00+05:30` ingests one 10-minute window. Like backfill, the CLI does not evaluate it.

Alerts come from evaluated 10-minute cycles: the scheduler (`SCHEDULER_ENABLED=true`) or **Run cycle** on the dashboard's Ingestion page (`POST /api/v1/operations/run-cycle`). A flag becomes an alert when the same fingerprint is seen on the next consecutive cycle.

### The mock clock

The sample reports cover one real day, 28 September 2026. The mock serves that day as recorded and every other date as a copy of it. Its simulated clock starts at `REPLAY_START`, or at 00:00 on 28 September 2026 when that is unset, and runs at `DEFAULT_CLOCK_SPEED` (1 = real time). Check it at `http://127.0.0.1:8001/api/v1/time`.

The dashboard shows the newest stored data. If the mock clock is behind the data you already stored, nothing new arrives and the charts stop at the last stored cycle. To follow today's date, set `REPLAY_START` in `mock-fusionsolar/.env` to today's local midnight with an offset (for example `REPLAY_START=2026-10-27T00:00:00+05:30`) and restart the mock. You can also move the running clock from the control page `http://127.0.0.1:8001/ui/`, or with:

```powershell
# Windows PowerShell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8001/api/v1/control/clock -ContentType 'application/json' -Body '{"jump_to": "2026-10-27T09:00:00+05:30"}'
```

```bash
# Linux / macOS
curl -X POST http://127.0.0.1:8001/api/v1/control/clock -H 'Content-Type: application/json' -d '{"jump_to": "2026-10-27T09:00:00+05:30"}'
```

Then run the backfill and `rebuild-baselines` again. The clock is in memory and resets when the mock restarts. Faults and cloud events for demos are on the same control page.

## 9. Open the system

| What | URL |
|---|---|
| Dashboard | http://localhost:5173 (sign in as `master`) |
| API docs (Swagger) | http://127.0.0.1:8000/docs |
| Backend liveness | http://127.0.0.1:8000/health/live -> `{"status":"live"}` |
| Backend readiness | http://127.0.0.1:8000/health/ready -> `{"status":"ready","application":"up","telemetry":"up"}`, or 503 when a database is down |
| Mock health | http://127.0.0.1:8001/api/v1/health |
| Mock clock | http://127.0.0.1:8001/api/v1/time |
| Mock control page | http://127.0.0.1:8001/ui/ |

The health checks are at `/health/...`, not under `/api/v1`. Every `/api/v1` route except `POST /api/v1/auth/login` needs a bearer token. See [docs/user-guide/api-and-auth.md](docs/user-guide/api-and-auth.md) and [docs/api.md](docs/api.md).

## 10. Run the tests

The full backend suite needs the database from step 5. Integration tests use `solaraim_app_test` and `solaraim_telemetry_test` and read `POSTGRES_PORT` from the environment or `infra/.env`.

```powershell
# Windows PowerShell
cd backend
$env:POSTGRES_PORT = "5433"
uv run pytest                        # everything
uv run pytest -m "not integration"   # unit tests only, no database
cd ..\mock-fusionsolar
uv run pytest
cd ..\frontend
npm test                             # Vitest
npm run lint                         # oxlint
npm run build                        # tsc -b && vite build
```

```bash
# Linux / macOS
(cd backend && POSTGRES_PORT=5433 uv run pytest)
(cd backend && uv run pytest -m "not integration")
(cd mock-fusionsolar && uv run pytest)
(cd frontend && npm test && npm run lint && npm run build)
```

### End-to-end (Playwright)

The e2e suite drives a browser against a backend in **test mode**, which adds the `POST /api/v1/operations/demo-scenario` and `POST /api/v1/operations/e2e-reset` routes. Before every run, `e2e/global-setup.ts` calls `e2e-reset`: it empties every table except roles and the master user, seeds the catalog again and reruns the demo scenario, so each run starts with one open alert and a monitored toggle string. It refuses databases whose name does not end in `_e2e` or `_test`. Set `E2E_SKIP_RESET=1` to keep the current state. Give it its own databases so it does not touch your data or the pytest databases.

1. Install the browser once: `cd frontend` then `npx playwright install chromium`.
2. Create, migrate and seed the e2e databases (the TimescaleDB image adds the extension to new databases):

   ```bash
   docker compose -f infra/docker-compose.yml exec db psql -U solaraim -d postgres -c "CREATE DATABASE solaraim_app_e2e;"
   docker compose -f infra/docker-compose.yml exec db psql -U solaraim -d postgres -c "CREATE DATABASE solaraim_telemetry_e2e;"
   ```

3. Stop your normal backend and `npm run dev`. Start the test-mode backend from `backend/`:

   ```powershell
   # Windows PowerShell
   $env:APP_ENV = "test"; $env:SOURCE_ADAPTER = "fake"; $env:SCHEDULER_ENABLED = "false"
   $env:APPLICATION_DATABASE_URL = "postgresql+psycopg://solaraim:solaraim@localhost:5433/solaraim_app_e2e"
   $env:TELEMETRY_DATABASE_URL = "postgresql+psycopg://solaraim:solaraim@localhost:5433/solaraim_telemetry_e2e"
   $env:CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:4173"
   $env:SEED_MASTER_PASSWORD = "choose-a-password"
   uv run python -m app.cli migrate
   uv run python -m app.cli seed
   uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

   ```bash
   # Linux / macOS
   export APP_ENV=test SOURCE_ADAPTER=fake SCHEDULER_ENABLED=false
   export APPLICATION_DATABASE_URL=postgresql+psycopg://solaraim:solaraim@localhost:5433/solaraim_app_e2e
   export TELEMETRY_DATABASE_URL=postgresql+psycopg://solaraim:solaraim@localhost:5433/solaraim_telemetry_e2e
   export CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:4173
   export SEED_MASTER_PASSWORD='choose-a-password'
   uv run python -m app.cli migrate && uv run python -m app.cli seed
   uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

4. In another terminal, from `frontend/`, with the same `SEED_MASTER_PASSWORD` set: `npm run e2e`. Playwright starts `npm run dev` on 5173 and a production preview on 4173 (for the offline spec) itself. It does not start the mock. A missing password fails with `SEED_MASTER_PASSWORD is required`.

The specs rewrite screenshots under `docs/evidence/`. Run `git checkout -- docs/evidence` afterwards unless you mean to update them. Close the test-mode terminal (environment variables set with `$env:` last only for that PowerShell window) before starting the normal backend again.

## 11. Stop everything and free the ports

Press `Ctrl+C` in each terminal. Then stop the database (the data stays in the volume):

```bash
docker compose -f infra/docker-compose.yml stop        # or: docker stop infra-db-1
```

`docker compose -f infra/docker-compose.yml down -v` also **deletes** the data volume. Use it only for a clean start.

If a port is still held by a process that did not exit:

```powershell
# Windows (PowerShell or cmd): find the PID in the last column, then end it
netstat -ano | findstr :8000
taskkill /PID 12345 /F
# PowerShell alternative
Get-NetTCPConnection -LocalPort 8000 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

```bash
# Linux / macOS
lsof -iTCP:8000 -sTCP:LISTEN     # shows the PID
kill <PID>                       # kill -9 <PID> if it does not stop
# Linux only, in one step:
fuser -k 8000/tcp
```

Repeat for 8001 (mock), 5173 (frontend) and 4173 (e2e preview).

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Yield card says **Yield history is not served by this API**, or **Month and year yield are not served by this API**, or a chart shows **Not Found** | The backend process was started before you pulled the code, so the route does not exist in it. Stop the backend (free port 8000 if needed) and start it again from the current code. Then refresh the page with `Ctrl+F5`. |
| `address already in use`, `[Errno 98]`, `[WinError 10048]`, or Vite says port 5173 is in use | An old process still holds the port. Free it as in step 11, then start again. Vite will not move to another port, because the backend's `CORS_ORIGINS` expect 5173. |
| `sqlalchemy.exc.OperationalError` / `connection refused` / `password authentication failed for user "solaraim"` on migrate, seed, the backend or tests; `/health/ready` returns 503 | The database is not running, or the backend is pointed at another PostgreSQL. Run `docker ps` and check that `infra-db-1` is up and maps the port you use (`0.0.0.0:5433->5432/tcp`). Start it with `docker start infra-db-1`. Make the port in both URLs in `backend/.env` match. For tests, set `POSTGRES_PORT` or `infra/.env`. A local PostgreSQL on 5432 answers with a password error because it has no `solaraim` user. |
| `relation "..." does not exist` | Run `uv run python -m app.cli migrate` from `backend/`. |
| Sign-in fails with **forbidden** | The password is correct, but the account is **inactive** or has **no role** (a wrong username or password says `unauthenticated` instead). An Administrator can reactivate it: **Users** page, turn on the account's **active** switch, or `PATCH /api/v1/users/{user_id}` with `{"active": true}` (and `{"role": "Viewer"}`, `Operator` or `Administrator` to give a role). For `master`, re-running `seed` gives it the Administrator role again if it has none. If no active Administrator can sign in, reactivate directly in the database: `docker compose -f infra/docker-compose.yml exec db psql -U solaraim -d solaraim_app -c "UPDATE users SET active = true WHERE username = 'master';"` |
| A page still shows old screens or old data after an update | The dashboard is a PWA and caches the app and `GET /api/v1` responses. Hard-refresh with `Ctrl+F5` (`Cmd+Shift+R` on macOS). If that is not enough, open DevTools > Application > Service workers > Unregister, then reload. |
| Charts stop at an old time, and nothing new appears | Nothing is ingesting. The mock clock may be behind your stored data, or the scheduler is off. See [The mock clock](#the-mock-clock) and `SCHEDULER_ENABLED`. |
| Vitest fails to start, or many frontend tests fail at once | Check `node --version`. Use Node 24. |
| `SEED_MASTER_PASSWORD is required` | Set it in the same shell before `seed` or `npm run e2e`. |

## Further reading

- [docs/api.md](docs/api.md): every route, permissions, errors, curl examples. The contract is [docs/openapi.json](docs/openapi.json).
- [docs/user-guide/dashboard.md](docs/user-guide/dashboard.md): each dashboard screen and what its numbers mean.
- [docs/user-guide/api-and-auth.md](docs/user-guide/api-and-auth.md): signing in and calling the API.
- [docs/user-guide/switch-to-northbound.md](docs/user-guide/switch-to-northbound.md): moving from the mock to the real FusionSolar API, and rolling back.
- [docs/adr/](docs/adr/): the decisions, such as the replay mock (ADR-0001), two databases (ADR-0004), baseline parameters (ADR-0005), detection thresholds and severities (ADR-0006), the frontend stack (ADR-0007), the Northbound adapter (ADR-0008), and JWT and password hashing (ADR-0009).
- [docs/evidence/](docs/evidence/): test runs and screenshots per phase.
- [backend/README.md](backend/README.md), [mock-fusionsolar/README.md](mock-fusionsolar/README.md), [frontend/README.md](frontend/README.md): details for each part.
