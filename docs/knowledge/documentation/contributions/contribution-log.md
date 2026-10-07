# Contribution log

## Phase 1 — Foundation and database

- Status: completed on 2026-09-29. Commits `a68d272`..`1c31eec` on `main`, including the test fix `892ef5c`, the `migrate` command `d98c80c`, and the `backend/README.md` commit `1c31eec`.
- Significant tasks completed:
  1. Repo skeleton and TimescaleDB compose.
  2. App factory, `/health/live`, and `/health/ready`.
  3. Settings and secret-redacting logging.
  4. Two engines and session factories, with readiness checks on the real engines.
  5. Application models and migration.
  6. Telemetry models, hypertables, and migration.
  7. Repositories for assets, users, configuration, and audit.
  8. Repositories for ingestion cycles and telemetry.
  9. Repositories for baselines, anomaly state, alerts, and maintenance.
  10. Seed CLI.
  11. Test harness (`tests/conftest.py`).
  12. `backend/README.md`, ADR-0003, ADR-0004, this log, and `docs/evidence/phase-01/`.
- Modules/components handled: `backend/app/` (api, core, database, models, repositories, cli), `backend/migrations/application/`, `backend/migrations/telemetry/`, `backend/tests/`, `infra/docker-compose.yml`, `infra/postgres/init.sql`, `backend/README.md`, `docs/adr/ADR-0003-synchronous-sqlalchemy-modular-monolith.md`, `docs/adr/ADR-0004-two-logical-databases.md`.
- Important technical decisions: [ADR-0003](../../../adr/ADR-0003-synchronous-sqlalchemy-modular-monolith.md) (synchronous SQLAlchemy, one FastAPI process) and [ADR-0004](../../../adr/ADR-0004-two-logical-databases.md) (two databases, no cross-database foreign keys). Open decisions in `plans/00-decisions.md` stay open; the provisional values Phase 1 actually set are listed in `backend/README.md`.
- Problems investigated and solved:
  - A first run of `uv run pytest -q` reported 86 passed and 1 error. It failed in teardown of `test_upgrade_fails_clearly_without_timescaledb` with `could not open relation with OID 34670` on `TRUNCATE`.
    - Cause: pooled connections of the application telemetry engine kept TimescaleDB catalog OIDs cached from before the test dropped and recreated the extension. It happened only when an earlier telemetry test had left a connection in the pool.
    - Fix: the test now disposes the telemetry engine after recreating the extension.
  - The completion command `uv run python -m app.cli migrate` returned `unknown command`. Added a `migrate` command that upgrades both Alembic environments to head, with an integration test.
- Testing/debugging performed: migrate both stores from empty to revision `0001`; hypertable check returned `environment_readings`, `inverter_readings`, and `string_readings`; seed created 1 plant, 2 inverters, 56 strings, 112 panels, and 1 user, and a second run created nothing. Pytest: 87 passed, 54.85s. Logs: `docs/evidence/phase-01/`.
- Lessons learned and limitations: Asset codes and ids (`uuid5` of namespace `uuid5(NAMESPACE_URL, "https://solaraim.local/assets")`) are stable and documented for the mock. Telemetry identity and the `inserted` / `already_present` / `conflict` outcomes are final. `SOURCE_ADAPTER` and `SOURCE_BASE_URL` are settings only. No retention or compression policy exists; Phase 3 carries that note. The seed covers two inverters and a placeholder of two panels per string. `create_app()` does not call `configure_logging`. `docs/` is gitignored, so this log, the ADRs, and the evidence files stay on disk unless that ignore rule changes.

## Phase 2 - Mock FusionSolar API

- Status: completed on 2026-10-07. Commits `f45ffa9`..`e2a8a3f` on `main`, author sda2003, including the review fixes `861d1db` (fixed `replay_start`), `ea66004` (plants and devices endpoints), and `e2a8a3f` (README, Dockerfile, compose service). The compose service was written but not built, because Docker was not available on the machine used.
- Significant tasks completed:
  1. Package, settings (`REPORTS_DIR`, `PLANT_TIMEZONE`, `DEFAULT_CLOCK_SPEED`, `REPLAY_START`), and `/health`.
  2. Header normalisation with a per-type mapping table.
  3. Report loader: type from row 4, local `Start Time`, `N/A` and `-` to null.
  4. Catalog builder with contract codes and `monitored_hint`.
  5. Per-device time series store with half-open range queries and coverage.
  6. Simulated clock: x1, x12, x60, pause, jump-to.
  7. Day looping forward and backward with `replayed: true`.
  8. Faults (`multiplier`, `disconnect`) and cloud events at read time.
  9. Readings endpoint clipped to simulated now, paginated at 5,000 rows.
  10. Control endpoints and the static page under `/ui`.
  11. JSON schemas in `mock-fusionsolar/contract/` for every response, checked in tests.
  12. `mock-fusionsolar/README.md`, Dockerfile, and the `mock-fusionsolar` service in `infra/docker-compose.yml`.
- Modules/components handled: `mock-fusionsolar/mock_fusionsolar/` (loader, model, replay, api), `mock-fusionsolar/ui/`, `mock-fusionsolar/contract/`, `mock-fusionsolar/tests/`, `mock-fusionsolar/reports/`, `mock-fusionsolar/README.md`, `mock-fusionsolar/Dockerfile`, `infra/docker-compose.yml`, `docs/adr/ADR-0001-report-replay-mock.md`.
- Important technical decisions: [ADR-0001](../../../adr/ADR-0001-report-replay-mock.md) (report-replay mock as the interim source). It also closes the Phase 2 open decision on varying report column names: missing required columns fail the file, unknown columns are logged and ignored, and the mapping table lives in `mock_fusionsolar/loader/headers.py`.
- Problems investigated and solved:
  - A review against the phase file found `GET /api/v1/plants` and `GET /api/v1/plants/{plant_id}/devices` returned 404, although both are contract data endpoints and Phase 3 asset sync needs them. Added both routes, `contract/plants.json` and `contract/devices.json`, and `tests/test_plants.py`.
  - `/time` reported the clock's internal anchor as `replay_start`, so the value moved to simulated now on every speed change or jump. Looping was unaffected because it uses report coverage. The clock now keeps the starting point separately, and the clock and control tests assert it stays fixed.
  - Task 12 had not been started: no README and no compose service. Both added.
- Testing/debugging performed: Pytest 68 passed. Against a running server: fault injection before and after, clipping to now, a 28-day backfill (30 pages, 126,224 string rows, 28 days, all `replayed: true`), and adding and removing a fault through the control page. Logs and screenshots: `docs/evidence/phase-02/`.
- Lessons learned and limitations: Only 2026-09-28 is real; every other day is a shifted copy, so Phase 4 baselines repeat one day until more reports are added and `/control/reload` is called. Gaps between covered days are also filled from the loop. Clock and faults reset on restart. `monitored_hint` uses the provisional `UNMONITORED_HINT_MAX_CURRENT_A=1.0`. `to` is clipped to now on a half-open window, so a row stamped exactly at now arrives with the next request. Handoff for Phase 3: base URL `http://127.0.0.1:8001/api/v1` (`http://mock-fusionsolar:8001/api/v1` in compose), schemas in `mock-fusionsolar/contract/`, and strings with `monitored_hint=false` are created as `monitored=false` on first sync.
