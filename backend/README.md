# SolarAIM backend

Phase 3 ingestion on the Phase 1 foundation: source adapters, asset sync, scheduled 10-minute cycles, validation, and historical backfill. Detection is not in this process yet.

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
| `SOURCE_ADAPTER` | `mock` (default), `fake`, or `northbound` |
| `SOURCE_BASE_URL` | Origin of the mock, without `/api/v1`. Default `http://127.0.0.1:8001` |
| `SOURCE_TIMEOUT_SECONDS` | Provisional HTTP timeout for the mock adapter, in seconds. Default 10 |
| `CYCLE_INTERVAL_MINUTES` | Provisional cycle length, in minutes. Default 10 |
| `MAX_STRING_CURRENT_A` | Provisional. String current above this, in amperes, is rejected. Default 30 |
| `MAX_STRING_VOLTAGE_V` | Provisional. String voltage above this, in volts, is rejected. Default 1500 |
| `ENVIRONMENT_MATCH_TOLERANCE_MINUTES` | Provisional. Nearest environment reading must fall within this many minutes. Default 10 |
| `JWT_SECRET` | Required. Never commit a real value. |
| `JWT_ALGORITHM` | Provisional `HS256` until Phase 6. |
| `JWT_EXPIRES_MINUTES` | Provisional 720 (12 hours) until Phase 6. |
| `SCHEDULER_ENABLED` | Default `false`. When `true`, the process runs the ingestion job. |
| `SEED_MASTER_PASSWORD` | Required only by the seed command. Not a settings field. |

`app.core.logging.configure_logging` redacts database-URL passwords, the JWT secret, bearer tokens, and query parameters named password, secret, token, or api_key. `create_app()` does not install that handler.

## Adapters

`SOURCE_ADAPTER` selects the client in `app/sources/registry.py`.

| Value | Client |
|---|---|
| `mock` | HTTP client for `mock-fusionsolar`. Validates each response with the Draft 2020-12 schemas in `backend/tests/fixtures/contract/`, converts timestamps to UTC, and retries only `SourceUnavailableError` (3 attempts, sleeps 0.5s, 1s, 2s). |
| `fake` | In-memory client fed from JSON fixtures. Used by tests. |
| `northbound` | Raises `NotImplementedError` until Phase 8. |

`SOURCE_BASE_URL` is the origin. The mock adapter requests `/api/v1/...` on that host. A readings `next` cursor is also resolved against the origin. Source-specific field names stay under `app/sources/mock/`.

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

A second run prints zeros. The master user is `master`. The password is stored as an argon2 hash from `argon2-cffi`'s `PasswordHasher` defaults. The same command inserts the inverter status map into `system_configuration` (`category=ingestion`, `key=inverter_status_map`) when that row is missing. Defaults: `grid connected` → `producing`, `standby` → `standby`, `shutdown` → `shutdown`, `fault` → `fault`. Match is case-insensitive with collapsed whitespace, and a known label may be followed by a space or a colon, so `Standby :  no sunlight` is `standby`. Any other text is `unknown` and is still stored.

The demo catalog is the plant shape the mock inventory reconciles:

| Asset | Code |
|---|---|
| Plant | `vallibel-dolahena-plant-1` (`Vallibel Dolahena - Plant 1`, timezone `Asia/Colombo`) |
| Logger | `mdb1`, stored as `logger_code` on each seeded inverter |
| Inverters | `mdb1-inverter-01`, `mdb1-inverter-02` |
| Strings | `<inverter-code>-pv01` through `<inverter-code>-pv28` |
| Panels | `<string-code>-panel-01` and `<string-code>-panel-02` |

`mppt_group` is `ceil(input_index / 4)`. String source ids on the seed are `<inverter-code>:PV<n>` (for example `mdb1-inverter-01:PV1`). `source_key` is `mock`. `sync-assets` then writes the mock device id onto a row it can match by code, and may update `name`. It keeps the row's uuid and its `monitored` value. Assets the source does not mention stay. The sample reports contain one inverter, so the seeded `mdb1-inverter-02` remains. Two panels per string are a placeholder topology.

## Ingestion commands

From `backend/`, with the mock running and `SOURCE_ADAPTER=mock`:

```text
uv run python -m app.cli sync-assets
uv run python -m app.cli run-cycle --window-start 2026-09-28T09:50:00+05:30
uv run python -m app.cli backfill --days 28
uv run python -m app.cli backfill --from 2026-09-01 --to 2026-09-28
```

`sync-assets` prints `created`, `updated`, and `unchanged`. A new string takes `monitored` from the source hint. An existing string keeps the value already stored.

`run-cycle` requires a timezone-aware `--window-start`. The window is half-open and `CYCLE_INTERVAL_MINUTES` long. It prints `status`, the window, and `readings_received`, `readings_stored`, `readings_rejected`.

`backfill --days N` takes the last N plant-local calendar days up to the day that contains source time. `--from` and `--to` are a half-open range; a date with no offset is local midnight in the plant timezone. Each yielded day is one cycle whose window is that span in UTC, not a 10-minute window. The end is capped at the latest completed cycle boundary in source time, so the scheduler can continue from there. A day whose cycle already `succeeded` is skipped. A `failed` or `partial` day is run again. The command prints one line per day.

Cycle windows use source time (`GET /api/v1/time` on the mock). The scheduler still wakes on the wall clock: `BackgroundScheduler`, interval `CYCLE_INTERVAL_MINUTES`, `coalesce=True`, `max_instances=1`, started from the `create_app()` lifespan only when `SCHEDULER_ENABLED=true`. Each wake runs every completed source window since the latest cycle for that source, oldest first. The first wake, when no cycle exists yet, runs only the latest completed window.

`status=succeeded` means no rejections and no conflicts. `partial` means some of either. `failed` means the fetch failed after retries, or the telemetry transaction raised. `already_present` is not a rejection. A `conflict` increments `readings_rejected` and is logged with ids only.

## Run

From `backend/`:

```text
uv run uvicorn app.main:app --reload
```

Set `SCHEDULER_ENABLED=true` in the environment before starting the process when the ingestion job should run. The default is `false`.

`GET /health/live` returns 200 and `{"status":"live"}` with no database. `GET /health/ready` checks both stores. It returns 200 and `"status":"ready"` when both are up, and 503 and `"status":"not_ready"` otherwise. The body includes `"application"` and `"telemetry"`, each `"up"` or `"down"`.

## Test

From `backend/`. Integration tests use `solaraim_app_test` and `solaraim_telemetry_test`. `tests/conftest.py` reads `POSTGRES_PORT` from the environment or from `infra/.env`.

```text
uv run pytest -m "not integration"
uv run pytest
```

The full suite needs the compose databases. On 2026-10-08, `uv run pytest` reported 176 passed and 1 failed. The failure is `test_migrate_upgrades_both_stores_to_head`, which still expects both stores at revision `0001`; telemetry head is `0002`. See `docs/evidence/phase-03/`.

## Asset ids

Ids are `uuid5(NAMESPACE, code)` so the same code is the same id in every environment.

```text
NAMESPACE = uuid5(uuid.NAMESPACE_URL, "https://solaraim.local/assets")
asset id = uuid5(NAMESPACE, code)
user id  = uuid5(NAMESPACE, "user:<username>")
```

`backend/app/cli/catalog.py` is the source of the namespace and the codes above.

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

`TelemetryRepository.environment_at(plant_id, observed_at, tolerance)` returns the nearest `environment_readings` row within `tolerance` on either side of `observed_at`, or none. The repository receives the tolerance. It does not read settings. Phase 5 joins environment at evaluation time. Ingestion stores the raw rows.

## Handoff to Phase 4

`plant_readings` is stored. The Phase 7 overview tile needs current plant power, so SmartLogger rows are persisted. The table is a hypertable on `observed_at` with no foreign key into the application database. Insert outcomes match the other telemetry tables.

`environment_at` is available for baseline building and evaluation.

Coverage after the 2026-10-08 evidence run (`docs/evidence/phase-03/`): `mock-fusionsolar/reports/` holds one real local day, 2026-09-28, for inverter `BN2531044120` (`mdb1-inverter-01`) and 28 strings. `backfill --days 28`, with source time paused at 2026-09-28T11:02:00+05:30, filled 28 local dates from 2026-09-01 00:00 through the 10:55 sample on 2026-09-28 (Asia/Colombo). The last window ends at 11:00, the latest completed cycle boundary. The other 27 dates are shifted copies of 2026-09-28. The store then held 123,676 string readings, 4,417 inverter readings, 7,098 environment readings, and 7,233 plant readings, for those 28 strings. 35 cycles, all `succeeded`, with `readings_rejected` total 0. Sync left seeded inverter `mdb1-inverter-02` and its 28 strings in place; those strings have no source readings. All 56 strings stay `monitored=true`, including PV5, PV14, PV19, and PV24, because sync does not change `monitored` on a row that already exists. Stored inverter rows are `producing` (3,973) and `standby` (444). The loaded day's texts are `Grid connected` and four `Standby : ...` texts. None map to `unknown`.

Telemetry has no retention or compression policy. This phase does not add one.

`python -m app.cli` implements `migrate`, `seed`, `sync-assets`, `run-cycle`, and `backfill`. Phase 4 adds `rebuild-baselines`.

## Open decisions carried forward

Values below stay provisional. Owners are in `plans/00-decisions.md`.

| Decision | Owner | Provisional value already in this tree |
|---|---|---|
| Irradiance bucket width, hour and month keys, minimum samples per baseline cell | Phase 4 | None in settings. Plan default: 100 W/m2 buckets, hour-of-day, calendar month, 12 samples. |
| Deviation threshold, direction, severity formula | Phase 5 | None in settings. Plan default: abnormal when actual is below 70% of expected at irradiance of at least 200 W/m2. |
| Auto-resolve of alerts when the string recovers | Phase 5 | Alerts do not auto-resolve. |
| Maintenance status set | Phase 5 | Schema allows `open`, `in_progress`, `completed`. |
| Password hashing parameters, JWT algorithm and expiry | Phase 6 | argon2 via `PasswordHasher` defaults. `JWT_ALGORITHM=HS256`. `JWT_EXPIRES_MINUTES=720`. Nothing issues tokens. |
| Northbound endpoint and field mapping | Phase 8 | `SOURCE_ADAPTER=northbound` raises `NotImplementedError`. |
| Notification channels beyond email | Phase 9 | None. |
| Retention and compression policy for telemetry | Not planned | No policy. |
