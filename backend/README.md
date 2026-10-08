# SolarAIM backend

Phase 1 foundation: a FastAPI application, two migrated databases, repositories, a deterministic demo seed, and the test harness later phases reuse.

## Setup

Python 3.12, [uv](https://docs.astral.sh/uv/), and Docker are required.

From the repository root, start TimescaleDB. `infra/postgres/init.sql` creates `solaraim_app`, `solaraim_telemetry`, `solaraim_app_test`, and `solaraim_telemetry_test` the first time the data volume is created.

```text
docker compose -f infra/docker-compose.yml up -d
```

The database listens on port 5432 unless `infra/.env` sets `POSTGRES_PORT`. Copy `backend/.env.example` to `backend/.env` and use that same port in both database URLs.

From `backend/`:

```text
uv sync
```

## Environment

| Variable | Role |
|---|---|
| `APP_ENV` | `development`, `test`, or `production` |
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL` |
| `APPLICATION_DATABASE_URL` | Application store, `postgresql+psycopg://...` |
| `TELEMETRY_DATABASE_URL` | Telemetry store on TimescaleDB |
| `SOURCE_ADAPTER` | `mock`, `northbound`, or `fake`. Validated only. |
| `SOURCE_BASE_URL` | `http` or `https` URL. Validated only. |
| `CYCLE_INTERVAL_MINUTES` | Provisional cycle length. Default 10. |
| `JWT_SECRET` | Required. Never commit a real value. |
| `JWT_ALGORITHM` | Provisional `HS256` until Phase 6. |
| `JWT_EXPIRES_MINUTES` | Provisional 720 (12 hours) until Phase 6. |
| `SCHEDULER_ENABLED` | Default `false`. |
| `SEED_MASTER_PASSWORD` | Required only by the seed command. Not a settings field. |

`app.core.logging.configure_logging` redacts database-URL passwords, the JWT secret, bearer tokens, and query parameters named password, secret, token, or api_key. `create_app()` does not install that handler.

## Migrate

From `backend/`, upgrade both stores to head:

```text
uv run python -m app.cli migrate
```

That runs the two Alembic environments below. Each reads its URL from settings.

```text
uv run alembic -c alembic.app.ini upgrade head
uv run alembic -c alembic.telemetry.ini upgrade head
```

The telemetry migration checks that the `timescaledb` extension is installed, then turns `string_readings`, `inverter_readings`, and `environment_readings` into hypertables on `observed_at`. On a database without the extension it raises `RuntimeError` and names the database. Revision `0002` adds `plant_readings` as a hypertable on `observed_at`.

## Seed

```powershell
$env:SEED_MASTER_PASSWORD = "choose-a-password"
uv run python -m app.cli seed
```

The command is idempotent. A first run on an empty application database prints:

```text
plants_created=1 inverters_created=2 strings_created=56 panels_created=112 users_created=1
```

A second run prints zeros. The master user is `master`. The password is stored as an argon2 hash from `argon2-cffi`'s `PasswordHasher` defaults.

The demo catalog is the plant shape the mock inventory must reuse:

| Asset | Code |
|---|---|
| Plant | `vallibel-dolahena-plant-1` (`Vallibel Dolahena - Plant 1`, timezone `Asia/Colombo`) |
| Logger | `mdb1`, stored as `logger_code` on each seeded inverter |
| Inverters | `mdb1-inverter-01`, `mdb1-inverter-02` |
| Strings | `<inverter-code>-pv01` through `<inverter-code>-pv28` |
| Panels | `<string-code>-panel-01` and `<string-code>-panel-02` |

`mppt_group` is `ceil(input_index / 4)`. String source ids are `<inverter-code>:PV<n>` (for example `mdb1-inverter-01:PV1`). `source_key` is `mock`. Two inverters are enough for tests; Phase 3 asset sync adds the rest of the mock inventory. Two panels per string are a placeholder topology.

## Run

From `backend/`:

```text
uv run uvicorn app.main:app --reload
```

`GET /health/live` returns 200 and `{"status":"live"}` with no database. `GET /health/ready` checks both stores. It returns 200 and `"status":"ready"` when both are up, and 503 and `"status":"not_ready"` otherwise. The body includes `"application"` and `"telemetry"`, each `"up"` or `"down"`.

## Test

From `backend/`. Integration tests use `solaraim_app_test` and `solaraim_telemetry_test`. `tests/conftest.py` reads `POSTGRES_PORT` from the environment or from `infra/.env`.

```text
uv run pytest -m "not integration"
uv run pytest
```

The full suite needs the compose databases. On 2026-09-29, `uv run pytest` reported 87 passed. See `docs/evidence/phase-01/`.

## Asset ids

Ids are `uuid5(NAMESPACE, code)` so the same code is the same id in every environment.

```text
NAMESPACE = uuid5(uuid.NAMESPACE_URL, "https://solaraim.local/assets")
asset id = uuid5(NAMESPACE, code)
user id  = uuid5(NAMESPACE, "user:<username>")
```

`backend/app/cli/catalog.py` is the source of the namespace and the codes above. The mock inventory in Phase 2 must use these codes.

## Telemetry identity

These rules are final. Telemetry rows store asset and cycle ids as UUIDs and do not declare foreign keys into the application database.

| Table | Identity |
|---|---|
| `string_readings` | Unique `(observed_at, source_key, string_id)`. Unique `(observed_at, source_key, source_record_id)` where `source_record_id` is not null. |
| `inverter_readings` | Primary key `(observed_at, source_key, inverter_id)`. |
| `environment_readings` | Primary key `(observed_at, source_key, plant_id)`. |
| `plant_readings` | Primary key `(observed_at, source_key, plant_id)`. |

`TelemetryRepository` insert returns one outcome per row:

- `inserted` — the identity is new.
- `already_present` — the identity matches and the measured values match. `ingestion_cycle_id` and `reading_id` are not compared.
- `conflict` — the identity matches but measured values differ, or the same non-null `source_record_id` is already stored for a different string identity.

## Handoff

Phase 2 and Phase 3 can rely on the asset codes, the `uuid5` rule, and the telemetry identity rules above.

`plant_readings` is stored. The Phase 7 overview tile needs current plant power, so SmartLogger rows are persisted. The table is a hypertable on `observed_at` with no foreign key into the application database. Insert outcomes match the other telemetry tables.

`SOURCE_ADAPTER` and `SOURCE_BASE_URL` are present on settings. No application module reads them.

No telemetry retention or compression policy exists. Phase 3 should carry that note; this phase does not add one.

`python -m app.cli` implements `migrate` and `seed`. Phase 3 adds `backfill`. Phase 4 adds `rebuild-baselines`.

## Open decisions carried forward

Values below stay provisional. Phase 1 does not close them. Owners are in `plans/00-decisions.md`.

| Decision | Owner | Provisional value already in this tree |
|---|---|---|
| Report column names that vary between FusionSolar versions | Phase 2 | None. The loader does not exist yet. |
| Irradiance bucket width, hour and month keys, minimum samples per baseline cell | Phase 4 | None in settings. Plan default: 100 W/m2 buckets, hour-of-day, calendar month, 12 samples. |
| Deviation threshold, direction, severity formula | Phase 5 | None in settings. Plan default: abnormal when actual is below 70% of expected at irradiance of at least 200 W/m2. |
| Auto-resolve of alerts when the string recovers | Phase 5 | Alerts do not auto-resolve. |
| Maintenance status set | Phase 5 | Schema allows `open`, `in_progress`, `completed`. |
| Password hashing parameters, JWT algorithm and expiry | Phase 6 | argon2 via `PasswordHasher` defaults. `JWT_ALGORITHM=HS256`. `JWT_EXPIRES_MINUTES=720`. Nothing issues tokens. |
| Northbound endpoint and field mapping | Phase 8 | `SOURCE_ADAPTER` and `SOURCE_BASE_URL` only. |
| Notification channels beyond email | Phase 9 | None. |
| Retention and compression policy for telemetry | Not planned | No policy. |
