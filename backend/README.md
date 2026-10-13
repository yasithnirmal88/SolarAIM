# SolarAIM backend

Phase 4 baselines on the Phase 3 ingestion path: expected-current cells, lookup with fallback, a nightly rebuild, and `rebuild-baselines`. Anomaly detection starts in Phase 5.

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
| `ENVIRONMENT_MATCH_TOLERANCE_MINUTES` | Provisional. Nearest environment reading must fall within this many minutes. Default 10. Also the baseline environment join. |
| `BASELINE_IRRADIANCE_BUCKET_W_M2` | Irradiance bucket width, in W/m2. Default 100. |
| `BASELINE_MIN_SAMPLES` | Minimum samples before a baseline cell is used. Default 12. |
| `BASELINE_MIN_IRRADIANCE_W_M2` | Provisional. Samples below this irradiance, in W/m2, are left out of a rebuild. Default 50. |
| `BASELINE_WINDOW_DAYS` | Provisional. Trailing days of telemetry included in a rebuild. Default 60. |
| `BASELINE_REBUILD_HOUR_LOCAL` | Provisional. Local hour (0-23) of the nightly baseline rebuild. Default 2. |
| `JWT_SECRET` | Required. Never commit a real value. |
| `JWT_ALGORITHM` | Provisional `HS256` until Phase 6. |
| `JWT_EXPIRES_MINUTES` | Provisional 720 (12 hours) until Phase 6. |
| `SCHEDULER_ENABLED` | Default `false`. When `true`, the process runs the ingestion job and one nightly baseline rebuild per plant. |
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

## Baselines

A baseline cell is the current one string normally produces for one irradiance bucket, one local hour, and one calendar month. Hour and month come from `observed_at` in the plant timezone (`Asia/Colombo`). The bucket is `floor(irradiance / BASELINE_IRRADIANCE_BUCKET_W_M2) * width`. Negative irradiance falls in bucket 0. `expected_current_a` is the median of the samples in the cell. `p10` and `p90` use linear interpolation. The builder writes a cell that has at least one sample. Lookup uses the cell only when `sample_count` is at least `BASELINE_MIN_SAMPLES` (12). [ADR-0005](../docs/adr/ADR-0005-baseline-parameters.md) records the 100 W/m2 width and the minimum of 12. The 60-day window, the 50 W/m2 minimum irradiance, and the 02:00 rebuild hour stay provisional.

A sample is a monitored string's reading whose inverter row at the same `observed_at` has `status_norm = producing`, joined to the nearest environment reading within `ENVIRONMENT_MATCH_TOLERANCE_MINUTES`, with irradiance at least `BASELINE_MIN_IRRADIANCE_W_M2`. A reading taken while an alert was active on that string is left out. The window ends at the latest stored string reading for the plant's monitored strings and starts `BASELINE_WINDOW_DAYS` earlier, inclusive at both ends. The window comes from stored telemetry.

`BaselineLookup.expected(string_id, observed_at, irradiance)` reads the effective version in this order:

1. `string` — that string's own cell.
2. `inverter` — the other monitored strings on the same inverter, same bucket, hour, and month. Expected current, p10, and p90 are each the sample-count-weighted median. `sample_count` is the sum.
3. `plant` — the same rule over the plant's other monitored strings.
4. `neighbour` — bucket minus one width and bucket plus one width, tried at string, then inverter, then plant. When both sides qualify, the values are interpolated between the bucket midpoints. When one side qualifies, that side is used.
5. `InsufficientBaseline` when none of those qualify, when the string is absent from the snapshot, when irradiance is missing, or when the plant has no effective version.

Confidence is `high` for a string cell with at least three times the minimum samples, `medium` for any other string result and for `inverter`, and `low` for `plant` and `neighbour`. Phase 5 builds one `BaselineLookup` per plant per cycle. The cells stay on that instance.

From `backend/`:

```text
uv run python -m app.cli rebuild-baselines
uv run python -m app.cli rebuild-baselines --window-days 60
```

The command rebuilds every plant and prints one line. Against the Phase 4 backfill it printed:

```text
code=vallibel-dolahena-plant-1 version=1 window=2026-07-29T18:25:00+00:00..2026-09-27T18:25:00+00:00 samples_used=939642 cells_written=44697 coverage=214/214 insufficient=
```

`version` is the new version number, or `none` when there is nothing to write. `window` is the UTC start and end. `samples_used` counts readings that passed the filters. `cells_written` counts cells with at least one sample. `coverage` is how many monitored strings have a cell at or above `BASELINE_MIN_SAMPLES`, over the monitored count. `insufficient` lists the other monitored string codes, comma-separated, and is empty when every monitored string qualifies. The command exits 0 when it writes a version or the plant has no readings, and non-zero when the rebuild raises. A bad argument exits 2. The write is one transaction: the new version becomes the only effective version for that plant, and versions older than the newest three are deleted. A failure leaves the previous effective version in place. Another plant's cells are left alone.

With `SCHEDULER_ENABLED=true`, process startup registers one job per plant. The id is `baseline-rebuild:<plant_id>`. The trigger is minute 0 of `BASELINE_REBUILD_HOUR_LOCAL` in the plant timezone, with `coalesce` and a single instance. The trigger follows the wall clock. The data window still comes from stored readings.

## Run

From `backend/`:

```text
uv run uvicorn app.main:app --reload
```

Set `SCHEDULER_ENABLED=true` in the environment before starting the process when the ingestion job and the nightly baseline rebuild should run. The default is `false`.

`GET /health/live` returns 200 and `{"status":"live"}` with no database. `GET /health/ready` checks both stores. It returns 200 and `"status":"ready"` when both are up, and 503 and `"status":"not_ready"` otherwise. The body includes `"application"` and `"telemetry"`, each `"up"` or `"down"`.

## Test

From `backend/`. Integration tests use `solaraim_app_test` and `solaraim_telemetry_test`. `tests/conftest.py` reads `POSTGRES_PORT` from the environment or from `infra/.env`.

```text
uv run pytest -m "not integration"
uv run pytest
```

The full suite needs the compose databases. On 2026-10-13, `uv run pytest` reported 236 passed in 135.82s. See `docs/evidence/phase-04/`.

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

## Handoff to Phase 5

`BaselineLookup` takes the application session, the plant id, and settings. `expected(string_id, observed_at, irradiance)` returns `ExpectedCurrent` or `InsufficientBaseline`. `ExpectedCurrent` carries `expected_current_a`, `p10_current_a`, `p90_current_a`, `level` (`string`, `inverter`, `plant`, or `neighbour`), `confidence` (`high`, `medium`, or `low`), `sample_count`, and `version`. `InsufficientBaseline` carries `string_id` and `version`. `version` is `None` when the plant has no effective cells. Build one instance per cycle and reuse it for every `expected` call in that cycle.

On 2026-10-13, loading the version 1 snapshot for `vallibel-dolahena-plant-1` took 2.924 seconds (`time.perf_counter`). The next 10,051 `expected` calls took 0.372 seconds, 37.0 microseconds each. Those calls used every monitored-string reading from `2026-09-14T01:15:00+00:00` through `2026-09-14T05:05:00+00:00` whose nearest environment irradiance was at least 200 W/m2. 8,981 returned `string` (6,199 `high`, 2,782 `medium`), 642 returned `neighbour` (`low`), and 428 returned `InsufficientBaseline`.

Every monitored string has at least one daylight string-level cell (bucket at least 200 W/m2 and `sample_count` at least 12). The rebuild report's `insufficient` list is empty, and no monitored string is limited to the plant level. Eight strings on the seeded inverters have expected current 0 A in all 90 of their qualifying daylight cells, local hours 6 through 17: `mdb1-inverter-01-pv05`, `mdb1-inverter-01-pv14`, `mdb1-inverter-01-pv19`, `mdb1-inverter-01-pv24`, and the same four indexes on `mdb1-inverter-02`. On inverters 03-09, sync stored the low-output strings as `monitored=false`. Inverters 01 and 02 already existed from seed, and sync leaves `monitored` as it is, so these eight stayed monitored. They are the candidates for `monitored=false`. `mdb1-inverter-04-pv04`, `mdb1-inverter-04-pv07`, and `mdb1-inverter-04-pv12` each have one qualifying daylight cell at 0 A, at local hour 6, and 89 other qualifying daylight cells. Phase 4 left every `monitored` flag as sync stored it.

All 252 strings have at least one string reading, including the 56 seeded on `mdb1-inverter-01` and `mdb1-inverter-02`. Thirty-eight strings on inverters 03-09 are already `monitored=false`. Their readings are stored and they are left out of the baseline.

This load covers local 2026-08-27 00:00 through 2026-09-27 23:55 (`2026-08-26T18:30:00+00:00` through `2026-09-27T18:25:00+00:00`) for 9 inverters. The store holds 1,510,570 string readings, 54,195 inverter readings, 8,830 environment readings, and 8,971 plant readings. The backfill wrote 32 day cycles: 10 `succeeded` and 22 `partial`, with 6,890 readings rejected. `alerts` had 0 rows, so this rebuild excluded no reading for an alert. When an alert exists, that string's readings from `first_detected_at` until the earliest non-null of `resolved_at` and `recovered_at` are left out of the sample set. Both timestamps null means the exclusion stays open. Sibling and plant levels are computed from the string cells, so an excluded reading feeds no level. [ADR-0005](../docs/adr/ADR-0005-baseline-parameters.md) records that difference from plan 04 section 2.3.

`python -m app.cli` implements `migrate`, `seed`, `sync-assets`, `run-cycle`, `backfill`, and `rebuild-baselines`.

Telemetry has no retention or compression policy.

## Open decisions carried forward

Values below stay provisional. Owners are in `plans/00-decisions.md`.

| Decision | Owner | Provisional value already in this tree |
|---|---|---|
| Deviation threshold, direction, severity formula | Phase 5 | None in settings. Plan default: abnormal when actual is below 70% of expected at irradiance of at least 200 W/m2. |
| Auto-resolve of alerts when the string recovers | Phase 5 | Alerts do not auto-resolve. |
| Maintenance status set | Phase 5 | Schema allows `open`, `in_progress`, `completed`. |
| Password hashing parameters, JWT algorithm and expiry | Phase 6 | argon2 via `PasswordHasher` defaults. `JWT_ALGORITHM=HS256`. `JWT_EXPIRES_MINUTES=720`. Nothing issues tokens. |
| Northbound endpoint and field mapping | Phase 8 | `SOURCE_ADAPTER=northbound` raises `NotImplementedError`. |
| Notification channels beyond email | Phase 9 | None. |
| Retention and compression policy for telemetry | Not planned | No policy. |
