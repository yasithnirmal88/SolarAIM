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

## Phase 3 — Source adapter and ingestion

- Status: completed on 2026-10-08. Implementation commits `5d8137d`..`0f99619` on `main`. This entry is part of the documentation commit that follows those.
- Significant tasks completed:
  1. Sources package: protocol, DTOs, errors, registry, and the fake adapter.
  2. Mock HTTP adapter with contract validation, UTC conversion, and retry.
  3. Asset sync onto the seeded hierarchy, preserving `monitored` and uuid.
  4. Validation, normalisation, and the inverter status map.
  5. Cycle orchestration with `succeeded`, `partial`, and `failed`, and one asset-sync retry.
  6. `environment_at`, nearest reading within tolerance.
  7. APScheduler on the wall clock, with source-time windows and catch-up.
  8. `sync-assets`, `run-cycle`, and resumable day-batch backfill.
  9. `plant_readings` hypertable and persistence of SmartLogger rows.
  10. `backend/README.md`, this log, and `docs/evidence/phase-03/`.
- Modules/components handled: `backend/app/sources/` (base, dto, registry, fake, mock), `backend/app/services/assets/service.py`, `backend/app/services/ingestion/` (service, validation, normalization), `backend/app/scheduler/`, `backend/app/cli/ingest.py`, `backend/app/repositories/telemetry.py`, `backend/app/repositories/ingestion_cycles.py`, `backend/app/models/telemetry/readings.py`, `backend/migrations/telemetry/versions/0002_create_plant_readings.py`, `backend/tests/`, `backend/README.md`.
- Important technical decisions: No new ADR. `plant_readings` is stored because the Phase 7 overview tile needs plant power. The table is a hypertable on `observed_at` with no foreign key into the application database. Telemetry still has no retention or compression policy. Open decisions in `plans/00-decisions.md` stay open; the provisional values this phase set are in `backend/README.md`.
- Problems investigated and solved:
  - Mock plant rows were keyed by the SmartLogger device id, so they did not match the plant. `de645b0` maps `source_asset_id` from the plant id on the request.
  - A backfill of the current local day ended at the next local midnight, so the scheduler treated that span as already covered and ingested nothing until source time passed midnight. `0a011ea` caps the backfill end at the latest completed cycle boundary in source time.
- Testing/debugging performed: `uv run pytest` from `backend/` reported 176 passed and 1 failed in 87.33s. The failure is `tests/integration/test_migrate_cli.py::test_migrate_upgrades_both_stores_to_head`, which still asserts both stores are revision `0001` after telemetry head became `0002`. Against the mock at x60: seven succeeded 10-minute cycles for 09:50–11:00 Asia/Colombo, 62 readings each, none rejected. `backfill --days 28` then stored 28 day windows (27 full days of 5,190 readings and a last day ending at 11:00 local); a second run skipped all 28. After that, 123,676 string readings for 28 strings, 7,233 plant readings, and `readings_rejected` total 0 across 35 cycles. Logs: `docs/evidence/phase-03/`.
- Lessons learned and limitations: Only 2026-09-28 in `reports/` is real, so the 28-day backfill repeats that day and Phase 4 baselines will do the same until more reports are added. Sync left seeded `mdb1-inverter-02` and its 28 strings in place, and it did not clear `monitored` on PV5, PV14, PV19, or PV24. `environment_at` is available for baselines and evaluation. The loaded day's inverter texts (`Grid connected` and four `Standby : ...` texts) normalise to `producing` and `standby`; none map to `unknown`. No retention or compression policy was added. The migrate test above was left as it is; this task recorded it and did not change the assertion.

## Phase 4 — Baselines

- Status: completed on 2026-10-13. Implementation commits `0309668`..`bc4a1e2` on `main`. This entry is part of the documentation commit that follows those.
- Significant tasks completed:
  0. Preconditions: migrate test expects telemetry revision `0002`, then reload of the 32 real report days.
  1. Irradiance bucket, local hour, and local month.
  2. Sample selection: environment join, inverter `producing`, monitored strings, alert exclusion.
  3. Versioned builder, percentiles, and the build report.
  4. Lookup with string, inverter, plant, and neighbour fallback.
  5. Nightly rebuild job and `rebuild-baselines`.
  6. Parameter study, defaults, and ADR-0005.
  7. `backend/README.md`, this log, and `docs/evidence/phase-04/`.
- Modules/components handled: `backend/app/services/baseline/` (`buckets.py`, `builder.py`, `lookup.py`), `backend/app/repositories/telemetry.py`, `backend/app/repositories/alerts.py`, `backend/app/repositories/baselines.py`, `backend/app/scheduler/jobs.py`, `backend/app/scheduler/runner.py`, `backend/app/cli/baselines.py`, `backend/app/cli/__main__.py`, `backend/app/core/config.py`, `backend/scripts/baseline_parameter_study.py`, `backend/tests/`, `backend/README.md`, `docs/adr/ADR-0005-baseline-parameters.md`.
- Important technical decisions: [ADR-0005](../../../adr/ADR-0005-baseline-parameters.md). Bucket width 100 W/m2 and minimum 12 samples are closed. The 60-day window, minimum irradiance 50 W/m2, and rebuild hour 02:00 stay provisional. The keys stay local hour and calendar month. The values live on `Settings` fields in `app/core/config.py`, set by environment variables. Phase 4 did not add a `ConfigurationService`. An excluded alert reading is left out of every level, because sibling and plant aggregates are computed from the string cells.
- Problems investigated and solved:
  - `tests/integration/test_migrate_cli.py` still asserted both stores were revision `0001` after telemetry head became `0002`. Phase 3 had left that assertion. `0309668` expects the application store at `0001` and telemetry at `0002`.
- Testing/debugging performed: `uv run pytest` from `backend/` on 2026-10-13 reported 236 passed in 135.82s. `backfill --from 2026-08-27 --to 2026-09-28` wrote 32 day cycles (10 `succeeded`, 22 `partial`, 6,890 readings rejected). `rebuild-baselines` wrote version 1 with 44,697 cells from 939,642 samples and string-level coverage 214/214. The parameter study compared widths 50/100/200 and minimum samples 6/12/24 in memory and wrote nothing. On 2026-10-13, loading the version 1 lookup took 2.924 seconds, and 10,051 `expected` calls on monitored daylight readings took 0.372 seconds (37.0 microseconds each): 8,981 `string`, 642 `neighbour`, 428 `InsufficientBaseline`. Logs: `docs/evidence/phase-04/`.
- Lessons learned and limitations: August is 5 days, so month-keyed cells for August stay thin (2,782 qualifying daylight cells at 100/12, against 16,444 in September). A new calendar month has no cells until that month collects samples. The median relative spread at the chosen settings is 0.765. The window, the 50 W/m2 floor, and the 02:00 rebuild hour were not varied. All 252 strings have readings, including the 56 seeded on inverters 01 and 02, so `strings_insufficient` is empty. Eight of those seeded strings (`pv05`, `pv14`, `pv19`, `pv24` on each of inverters 01 and 02) have expected current 0 A in every qualifying daylight cell and stayed `monitored=true` because sync does not change that flag on an existing row. The same indexes are already `monitored=false` on inverters 03-09. No alert row existed, so exclusion removed nothing; an excluded reading still feeds no fallback level. Telemetry still has no retention or compression policy.

## Phase 5 — Detection, alerts, maintenance

- Status: completed on 2026-10-15. Implementation commits `af5a8d2`..`fb47936` on `main`, author Yasith Nirmal Peiris. This entry is part of the documentation commit that follows those.
- Significant tasks completed:
  1. Eligibility, with one test per reason code.
  2. Outcome, fingerprint, and severity.
  3. Confirmation state machine.
  4. `AnalysisService.evaluate_cycle`, with transitions in `anomaly_evaluations.context_json`. Application migration `0002`.
  5. `EventDispatcher` and `AlertService`, including acknowledge, resolve, and audit.
  6. `MaintenanceService`.
  7. Scheduler tick evaluates a `succeeded` or `partial` cycle, and an analysis failure leaves the cycle status as ingestion closed it.
  8. Scenario tests: cloud, sustained fault, stale, night, and `monitored=false` mid-sequence.
  9. In-memory threshold study, ratio 0.60, and ADR-0006. The three Phase 5 decisions are closed.
  10. `demo_two_cycle.py`, `backend/README.md`, the Phase 6 handoff, `docs/evidence/phase-05/`, and this log.
- Modules/components handled: `backend/app/services/analysis/` (`evaluator.py`, `fingerprints.py`, `confirmation.py`, `service.py`), `backend/app/services/alerts/service.py`, `backend/app/services/maintenance/service.py`, `backend/app/services/audit/service.py`, `backend/app/core/events.py`, `backend/app/core/errors.py`, `backend/app/core/config.py`, `backend/app/scheduler/jobs.py`, `backend/app/repositories/anomaly.py`, `backend/app/repositories/alerts.py`, `backend/app/repositories/maintenance.py`, `backend/app/repositories/ingestion_cycles.py`, `backend/app/models/application/anomaly.py`, `backend/migrations/application/versions/0002_evaluation_context_and_unique_cycle.py`, `backend/scripts/detection_threshold_study.py`, `backend/scripts/demo_two_cycle.py`, `backend/tests/`, `backend/README.md`, `docs/adr/ADR-0006-detection-thresholds.md`.
- Important technical decisions: [ADR-0006](../../../adr/ADR-0006-detection-thresholds.md). Low-current ratio 0.60, high-current ratio 1.40, zero current at or below 0.2 A when the sibling median is above 1.0 A, high severity for low current below 0.50, evaluation irradiance 200 W/m2, stale tolerance 15 minutes. Alerts do not auto-resolve. Maintenance statuses stay `open`, `in_progress`, `completed`. Transitions live in `context_json`. There is no `confirmation_transitions` table. `mark_recovered(string_id, fingerprint, at)` takes the string and the fingerprint. The keys stay `Settings` fields. The study replays stored September telemetry in memory, because a second mock ingest of the same window writes `conflict` rows.
- Problems investigated and solved:
  - `f2e4996`: after a gap, confirmation can return to `potential` while the alert stays open. A later normal cycle emitted `reset` and left `recovered_at` unset. The normal cycle now calls `mark_recovered`.
  - `d997bc4`: a night or stale cycle can clear a restarted flag to `none` while the alert is still open. The following normal reading sets `recovered_at`. An ineligible cycle does not set it. The integration test is confirm, gap, re-flag, night, then normal.
- Testing/debugging performed: `uv run pytest tests/integration/test_detection_scenarios.py -v` on 2026-10-15 reported 5 passed in 13.18s. `uv run pytest` from `backend/` on 2026-10-15 reported 348 passed in 164.55s. The threshold study on 2026-10-14, at ratio 0.60 with no fault, counted 167.81 flags/h, 34.19 alerts/h, and 334.52 false alerts/day over 1,585 daylight windows (264.2 h). Factor 0.5 alerted 90.5% of faulted string-days, median 2 cycles. The 2026-09-29 demo (`docs/evidence/phase-05/demo-run.log`) ran seven succeeded cycles on `mdb1-inverter-01-pv01`, 62 readings stored and 0 rejected in each. The cloud cycle (ratio 0.3903) flagged and the next cycle cleared it, with no alert. The 0.5 fault flagged at ratio 0.5097 and confirmed at ratio 0.5915. The third fault window was normal at ratio 0.8308 (actual 5.5500 A, expected 6.6800 A), so the alert recovered at 10:55 and stayed `open`. The following clear cycle left that row unchanged. The psql dump after the run shows 7 alerts and 24 confirmation rows, including six open `high_current` alerts on other strings of inverter-01. Logs: `docs/evidence/phase-05/`.
- Lessons learned and limitations: A half-current fault does not stay abnormal when the scaled reading is still at least 0.60 of expected. On this run that happened at 10:50, ratio 0.8308, so the demo recovered the pv01 alert on the third fault window and printed no refresh. The same seven cycles also confirmed `high_current` on `pv09`, `pv10`, `pv11`, `pv12`, `pv15`, and `pv16`. The September replay still produces 334.52 false alerts a day at the chosen ratio, and that count is a lower bound because the baseline was built from the same days. Phase 5 left every `monitored` flag as it was, including the eight strings whose daylight expected current is 0 A. `run-cycle` and `backfill` do not evaluate. Telemetry still has no retention or compression policy. Phase 6 has the service signatures and no HTTP routes yet.
