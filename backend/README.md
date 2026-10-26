# SolarAIM backend

Phase 6 REST API on the Phase 5 detection path. One master user signs in for an HS256 access token. The other `/api/v1` routes require that token. [ADR-0009](../docs/adr/ADR-0009-jwt-and-password-hashing.md) records the password hash and the token lifetime. The call reference is [docs/api.md](../docs/api.md).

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
| `SOURCE_TIMEOUT_SECONDS` | Provisional HTTP timeout for the source adapter, in seconds. Default 10 |
| `NORTHBOUND_BASE_URL` | Management-system origin. Empty unless `SOURCE_ADAPTER=northbound`. An http(s) origin with no path and no user info. |
| `NORTHBOUND_USER_NAME` | API account name. The login field is `userName`. Empty by default. Do not commit a real value. |
| `NORTHBOUND_SYSTEM_CODE` | API account password. The login field is `systemCode`. Empty by default. Do not commit a real value. |
| `CYCLE_INTERVAL_MINUTES` | Provisional cycle length, in minutes. Default 10 |
| `MAX_STRING_CURRENT_A` | Provisional. String current above this, in amperes, is rejected. Default 30 |
| `MAX_STRING_VOLTAGE_V` | Provisional. String voltage above this, in volts, is rejected. Default 1500 |
| `ENVIRONMENT_MATCH_TOLERANCE_MINUTES` | Provisional. Nearest environment reading must fall within this many minutes. Default 10. Also the baseline environment join. |
| `BASELINE_IRRADIANCE_BUCKET_W_M2` | Irradiance bucket width, in W/m2. Default 100. |
| `BASELINE_MIN_SAMPLES` | Minimum samples before a baseline cell is used. Default 12. |
| `BASELINE_MIN_IRRADIANCE_W_M2` | Provisional. Samples below this irradiance, in W/m2, are left out of a rebuild. Default 50. |
| `BASELINE_WINDOW_DAYS` | Provisional. Trailing days of telemetry included in a rebuild. Default 60. |
| `BASELINE_REBUILD_HOUR_LOCAL` | Provisional. Local hour (0-23) of the nightly baseline rebuild. Default 2. |
| `STALE_TOLERANCE_MINUTES` | A reading older than this many minutes before the window is stale. Default 15. |
| `EVAL_MIN_IRRADIANCE_W_M2` | Irradiance below this, in W/m2, is night. Default 200. |
| `ZERO_CURRENT_A` | Current at or below this, in amperes, is treated as zero. Default 0.2. |
| `ZERO_CURRENT_SIBLING_MIN_A` | Sibling median above this, in amperes, confirms zero current. Default 1.0. |
| `LOW_CURRENT_RATIO` | Deviation ratio below this is low current. A ratio equal to this is normal. Default 0.60. |
| `HIGH_CURRENT_RATIO` | Deviation ratio above this is high current. A ratio equal to this is normal. Default 1.40. |
| `LOW_CURRENT_HIGH_SEVERITY_RATIO` | Low-current ratio below this is high severity. Default 0.50. |
| `JWT_SECRET` | Required. Never commit a real value. |
| `JWT_ALGORITHM` | `HS256`. [ADR-0009](../docs/adr/ADR-0009-jwt-and-password-hashing.md). |
| `JWT_EXPIRES_MINUTES` | Access-token lifetime in minutes. Default 720 (12 hours). |
| `CORS_ORIGINS` | Comma-separated browser origins. Default `http://localhost:5173,http://127.0.0.1:5173`. |
| `SCHEDULER_ENABLED` | Default `false`. When `true`, the process runs the ingestion job, a notification retry every 5 minutes, and one nightly baseline rebuild per plant. |
| `ALERTS_ENABLED` | Default `true`. `false` keeps evaluations and confirmation states and does not publish a confirmed alert, so no mail is sent. Nothing turns it back on. It is not on the settings screen. |
| `SMTP_HOST` | SMTP host for confirmed-alert email. Empty does not connect. |
| `SMTP_PORT` | SMTP port. Default 587. The client uses STARTTLS. |
| `SMTP_USER` | SMTP username. Empty skips login. Redacted in logs. |
| `SMTP_PASSWORD` | SMTP password. Empty skips login. Redacted in logs. Never commit a real value. |
| `SMTP_FROM` | From address. Empty does not connect. |
| `FRONTEND_BASE_URL` | Dashboard origin used in alert links. Default `http://localhost:5173`. |
| `SEED_MASTER_PASSWORD` | Required only by the seed command. Not a settings field. |
| `CREATE_USER_PASSWORD` | Required only by `create-user`. Not a settings field. |

`app.core.logging.configure_logging` redacts database-URL passwords, the JWT secret, the SMTP user and password, bearer tokens, and query parameters named password, secret, token, or api_key. `create_app()` installs that handler.

## Adapters

`SOURCE_ADAPTER` selects the client in `app/sources/registry.py`.

| Value | Client |
|---|---|
| `mock` | HTTP client for `mock-fusionsolar`. Validates each response with the Draft 2020-12 schemas in `backend/tests/fixtures/contract/`, converts timestamps to UTC, and retries only `SourceUnavailableError` (3 attempts, sleeps 0.5s, 1s, 2s). |
| `fake` | In-memory client fed from JSON fixtures. Used by tests. |
| `northbound` | `NorthboundClient` for the FusionSolar API account. Login, fields, errors, and call limits are [ADR-0008](../docs/adr/ADR-0008-northbound-adapter.md). `NORTHBOUND_BASE_URL`, `NORTHBOUND_USER_NAME`, and `NORTHBOUND_SYSTEM_CODE` are required. `sync-assets` for this adapter requires `--dry-run`. |

`SOURCE_BASE_URL` is the origin. The mock adapter requests `/api/v1/...` on that host. A readings `next` cursor is also resolved against the origin. Source-specific field names stay under `app/sources/mock/`.

Switch-over, the provisional 24-hour shadow period, and rollback with `SOURCE_ADAPTER=mock` are in [docs/user-guide/switch-to-northbound.md](../docs/user-guide/switch-to-northbound.md). The mock process stays installed.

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

`sync-assets` prints `created`, `updated`, and `unchanged`. A new string takes `monitored` from the source hint. An existing string keeps the value already stored. For `northbound`, the same command requires `--dry-run` and prints `proposed` and `unmatched` lines instead. It does not write. The steps are in [docs/user-guide/switch-to-northbound.md](../docs/user-guide/switch-to-northbound.md).

`run-cycle` requires a timezone-aware `--window-start`. The window is half-open and `CYCLE_INTERVAL_MINUTES` long. It prints `status`, the window, and `readings_received`, `readings_stored`, `readings_rejected`.

`backfill --days N` takes the last N plant-local calendar days up to the day that contains source time. `--from` and `--to` are a half-open range; a date with no offset is local midnight in the plant timezone. Each yielded day is one cycle whose window is that span in UTC, not a 10-minute window. The end is capped at the latest completed cycle boundary in source time, so the scheduler can continue from there. A day whose cycle already `succeeded` is skipped. A `failed` or `partial` day is run again. The command prints one line per day.

Cycle windows use source time (`GET /api/v1/time` on the mock). The scheduler still wakes on the wall clock: `BackgroundScheduler`, interval `CYCLE_INTERVAL_MINUTES`, `coalesce=True`, `max_instances=1`, started from the `create_app()` lifespan only when `SCHEDULER_ENABLED=true`. Each wake runs every completed source window since the latest cycle for that source, oldest first. The first wake, when no cycle exists yet, runs only the latest completed window. After a window closes `succeeded` or `partial`, that same tick evaluates it. See Detection.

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

## Detection

An abnormal evaluation is a flag. The same fingerprint on the same string in the next consecutive cycle confirms an alert. Consecutive means the window of the previous abnormal cycle equals this window's start minus `CYCLE_INTERVAL_MINUTES`. A normal cycle resets a potential flag. A normal cycle after `confirmed` sets `recovered_at` and leaves the alert status unchanged. An ineligible cycle resets a potential flag and leaves a confirmed row as it is. Missing, stale, and invalid readings are ineligible and never confirm. Flags are not notified. [ADR-0006](../docs/adr/ADR-0006-detection-thresholds.md) records the thresholds.

Only a cycle whose status is `succeeded` or `partial`, and whose window is exactly `CYCLE_INTERVAL_MINUTES` long, is evaluated, and each cycle only once. A day-long backfill cycle is skipped. An unknown cycle id raises `ValueError`. `evaluate_cycle` evaluates every string of every active plant and commits once.

`run_ingestion_window` in `app/scheduler/jobs.py` is what the scheduler tick calls. When analysis raises, the error is logged with the cycle id and the error type, the application session is rolled back, and the cycle row stays as ingestion closed it. `run-cycle` and `backfill` stay ingestion-only.

The first matching eligibility reason wins:

1. `not_monitored`
2. `stale` — no reading in `[window_start - STALE_TOLERANCE_MINUTES, window_end)`
3. `no_reading` — the latest reading in that range falls before `window_start`
4. `invalid_value` — current is non-finite or negative. A `clamped` reading of 0 A is valid.
5. `no_environment` — no environment row within `ENVIRONMENT_MATCH_TOLERANCE_MINUTES`, or its irradiance is null
6. `night` — irradiance is below `EVAL_MIN_IRRADIANCE_W_M2`
7. `inverter_not_producing` — no inverter row at the same `(inverter_id, observed_at)`, or `status_norm` is not `producing`
8. `insufficient_baseline` — lookup returns `InsufficientBaseline`, or expected current is at or below `ZERO_CURRENT_A`

For an eligible string, `deviation_ratio` is actual current divided by expected current. Precedence:

1. `zero_current` when actual current is at or below `ZERO_CURRENT_A` and the median of the other monitored strings on the same inverter that have a valid cycle reading is above `ZERO_CURRENT_SIBLING_MIN_A`. With no such siblings this rule does not fire.
2. `low_current` when the ratio is below `LOW_CURRENT_RATIO`.
3. `high_current` when the ratio is above `HIGH_CURRENT_RATIO`.
4. Otherwise `normal`.

`zero_current` is severity `high`. `low_current` below `LOW_CURRENT_HIGH_SEVERITY_RATIO` is `high`; any other `low_current` is `medium`. `high_current` is `low`. `normal` has no fingerprint and no severity. The fingerprint strings are `zero_current`, `low_current`, and `high_current`.

One confirmation row is stored per `(string_id, fingerprint)`, with state `none`, `potential`, or `confirmed`. When a row changes, that evaluation's `context_json` is `{"transitions": [{"fingerprint", "from_state", "to_state", "consecutive_count"}]}`. There is no `confirmation_transitions` table.

A confirmed event opens one active alert per `(string, fingerprint)`. A later abnormal cycle on that same fingerprint refreshes it: `last_seen_at` moves to this reading, severity rises only (`low`, then `medium`, then `high`), and `recovered_at` is cleared. When the active alert has already been resolved, that cycle opens a new alert. `acknowledge` moves `open` to `acknowledged`. `resolve` moves `open` or `acknowledged` to `resolved` and requires a note. Each user action writes one audit row and commits. Opening or refreshing an alert is not audited.

Maintenance statuses are `open`, `in_progress`, and `completed`. `complete` requires a note and does not change the alert.

From `backend/`, with the mock running and `SOURCE_ADAPTER=mock`:

```text
uv run python scripts/demo_two_cycle.py
uv run python scripts/demo_two_cycle.py --start 2026-09-29T10:00:00+05:30
```

The script drives `POST /api/v1/control/clock`, `POST /api/v1/control/cloud`, `POST /api/v1/control/faults`, and `DELETE /api/v1/control/faults/{id}`, then runs `run_ingestion_window` for each window. It refuses when an ingestion cycle already overlaps that range. The saved run is `docs/evidence/phase-05/demo-run.log`. Its first window is `2026-09-29T10:00:00+05:30` on `mdb1-inverter-01-pv01` (mock id `BN2531044120:PV1`). Cloud factor 0.4 covers 10:00–10:10. A multiplier fault of 0.5 covers 10:30–11:00 and is deleted before 11:00–11:10. All seven cycles are `succeeded`, each with `received=62`, `stored=62`, `rejected=0`.

| Window (Asia/Colombo) | pv01 evaluation | Confirmation and alert |
|---|---|---|
| 10:00–10:10 cloud | abnormal `low_current`, severity `high`, ratio 0.3903, actual 1.6040 A, expected 4.1100 A, irradiance 429 | `none` → `potential`, count 1. No alert. |
| 10:10–10:20 clear | normal, ratio 0.9648 | `potential` → `none`. No alert. |
| 10:20–10:30 gap | normal, ratio 0.9859 | No transition. No alert. |
| 10:30–10:40 fault | abnormal `low_current`, severity `medium`, ratio 0.5097 | `none` → `potential`. No alert. |
| 10:40–10:50 fault | abnormal `low_current`, severity `medium`, ratio 0.5915 | `potential` → `confirmed`, count 2. Alert `a8f2b77f-c8d3-44c9-b516-0fd2a24292e9` opened, status `open`, severity `medium`. `first_detected_at` 10:35, `confirmed_at` and `last_seen_at` 10:45. |
| 10:50–11:00 fault | normal, ratio 0.8308, actual 5.5500 A, expected 6.6800 A, irradiance 654 | `confirmed` → `none`. `recovered_at` 10:55. Status stayed `open`. |
| 11:00–11:10 clear | normal, ratio 0.9260 | No transition. The same alert row, still `open`, `recovered_at` still 10:55. |

The 10:50 window stayed at or above the 0.60 ratio after the 0.5 scale, so that cycle recovered the alert. The log has no refresh line for pv01.

`docs/evidence/phase-05/demo-tables.txt` is the psql dump of `alerts` and `anomaly_confirmation_states` after that run: 7 alerts and 24 confirmation rows. pv01 matches the log (`low_current`, `open`, `medium`, `recovered_at` `2026-09-29 05:25:00+00`, state `none`, count 0). Six other strings on inverter-01 (`pv09`, `pv10`, `pv11`, `pv12`, `pv15`, `pv16`) are open `high_current` alerts at severity `low`, with empty `recovered_at`, `first_detected_at` `2026-09-29 05:25:00+00`, `confirmed_at` `2026-09-29 05:35:00+00`, and confirmation state `confirmed` count 2. The other 18 confirmation rows are `none` with count 0. The dump does not list `pv05`, `pv14`, `pv19`, or `pv24`.

## Authentication

The password hash is argon2-cffi `PasswordHasher()` with no arguments, the same hasher the seed command uses. The access token is HS256, lasts `JWT_EXPIRES_MINUTES` (default 720), and carries `sub`, `iat`, `exp`, and `role`. Send it as `Authorization: Bearer <access_token>`. [ADR-0009](../docs/adr/ADR-0009-jwt-and-password-hashing.md) records the hashing choice and the Phase 10 role-claim consequence. There is no refresh token and no denylist, so a role change does not revoke a token already issued. That token keeps its old role until `exp`. The account signs in again to receive the new role.

`POST /api/v1/auth/login` takes JSON `{"username", "password"}` and returns `access_token`, `token_type` (`bearer`), and `expires_at`. An unknown username and a wrong password are both 401. An inactive user whose password matches, and an account with no role, are 403. `GET /api/v1/auth/me` returns the account, the token role, its permissions, and `must_change_password`. `POST /api/v1/auth/logout` returns 204. The client discards the token. The server leaves it valid until `expires_at`.

Every other `/api/v1` route requires a valid token and a permission. `GET /health/live` and `GET /health/ready` do not. `require_permission` reads the matrix in `app/services/auth/permissions.py`. Reads use `view`. Asset-mapping reads use `run_operations`. Viewer has `view` only. Operator adds acknowledge, resolve, maintenance, and `toggle_monitored`. Administrator has every permission, including configuration, operations, and `manage_users`.

`python -m app.cli create-user` assigns Administrator:

```powershell
$env:CREATE_USER_PASSWORD = "choose-a-password"
uv run python -m app.cli create-user --username NAME --email name@example.com
```

The id is `uuid5` of `user:<username>` in the asset namespace. A duplicate username exits 1. The password is read from `CREATE_USER_PASSWORD` and is not a settings field.

The call list, the error envelope, and curl examples are in [docs/api.md](../docs/api.md). Sign-in steps for an operator are in [docs/user-guide/api-and-auth.md](../docs/user-guide/api-and-auth.md).

## Run

From `backend/`:

```text
uv run uvicorn app.main:app --reload
```

Set `SCHEDULER_ENABLED=true` in the environment before starting the process when the ingestion job and the nightly baseline rebuild should run. The default is `false`.

`GET /health/live` returns 200 and `{"status":"live"}` with no database. `GET /health/ready` checks both stores. It returns 200 and `"status":"ready"` when both are up, and 503 and `"status":"not_ready"` otherwise. The body includes `"application"` and `"telemetry"`, each `"up"` or `"down"`. With the server running, `http://127.0.0.1:8000/docs` is the interactive API document. The committed copy is `docs/openapi.json`.

## Test

From `backend/`. Integration tests use `solaraim_app_test` and `solaraim_telemetry_test`. `tests/conftest.py` reads `POSTGRES_PORT` from the environment or from `infra/.env`.

```text
uv run pytest -m "not integration"
uv run pytest
```

The full suite needs the compose databases. On 2026-10-21, `uv run pytest --tb=line` from `backend/` with `POSTGRES_PORT=5433` reported 1 failed, 523 passed, and 133 warnings in 267.08s. The failure is `tests/unit/test_auth.py::test_issue_and_decode_token_round_trip`: the token is signed at 2026-10-15 12:00 UTC, so it expires at 2026-10-16 00:00 UTC, and decode checks the wall clock. See `docs/evidence/phase-06/`.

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

## Handoff to Phase 7

The frontend calls this API only. The committed contract is `docs/openapi.json` (43 paths, written from `app.openapi()` on 2026-10-27 with `APP_ENV=development`). With the server running, the same document is at `http://127.0.0.1:8000/openapi.json`, Swagger UI at `/docs`, and ReDoc at `/redoc`. The narrative, the error envelope, and curl examples are in `docs/api.md`.

Plant power is `GET /plants/{id}/plant-reading`. Flag items include the cycle window (`window_start` and `window_end` from `last_abnormal_cycle_id`).

`CORS_ORIGINS` defaults to `http://localhost:5173,http://127.0.0.1:5173`. Credentials are off. The allowed request headers are `Authorization` and `Content-Type`. The token is that header, not a cookie.

Phase 10 replaced the permission stub. `require_permission` reads the matrix, and the token carries `role`. The paragraph above in Authentication is the current behaviour. `POST /api/v1/auth/login` is still the only `/api/v1` route with no token. Health stays at `GET /health/live` and `GET /health/ready`.

`create_app` stores one `Settings` object on `app.state.settings`. On startup, `overlay_settings` copies stored allow-listed `system_configuration` values onto that object. A missing table or a down database leaves the environment defaults. `inverter_status_map` is not a `Settings` field, so the overlay skips it and `GET /configuration/ingestion` reads the JSON row. A PUT writes the row, audits `configuration.update`, and updates the in-memory field when the key is a `Settings` field. Reading routes use `app.state.settings`, so the next request on this process sees the PUT. When the scheduler is running and the key is `cycle_interval_minutes` or `baseline_rebuild_hour_local`, the route also rebuilds that job's trigger from the updated settings. With `SCHEDULER_ENABLED=false` (the default) there is no job to rebuild.

There is still no `confirmation_transitions` table. A changed confirmation row is stored on the evaluation as `context_json`. CLI `run-cycle` and `backfill` stay ingestion-only. `POST /api/v1/operations/run-cycle` calls `run_ingestion_window`, so analysis runs. `GET /plants/{id}/latest` does not include flags or alerts. Sync still does not overwrite `monitored`. Phase 5 left these eight strings `monitored=true`, and Phase 6 did not change that in seed or sync: `mdb1-inverter-01-pv05`, `mdb1-inverter-01-pv14`, `mdb1-inverter-01-pv19`, `mdb1-inverter-01-pv24`, and the same four indexes on `mdb1-inverter-02`. Expected current at or below `ZERO_CURRENT_A` is `insufficient_baseline`. Telemetry has no retention or compression policy.

## Open decisions carried forward

Values below stay provisional. Owners are in `plans/00-decisions.md`.

| Decision | Owner | Provisional value already in this tree |
|---|---|---|
| Northbound endpoint and field mapping | Phase 8 | Closed in [ADR-0008](../docs/adr/ADR-0008-northbound-adapter.md). `SOURCE_ADAPTER=northbound` uses that mapping. Default adapter remains `mock`. |
| Notification channels beyond email | Phase 9 | None. |
| Retention and compression policy for telemetry | Not planned | No policy. |
