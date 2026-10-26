# Phase 8 evidence

Recorded 2026-10-26. Owner: sda2003. The mapping, call limits, shadow switch, and fixture baseline comparison are in [ADR-0008](../../adr/ADR-0008-northbound-adapter.md).

This directory contains this index only. No dry-run transcript, no shadow-mode log, and no live confirmed alert were saved. No live Northbound capture was taken. The fixtures below are documentation examples.

| Item | What it shows |
|---|---|
| [ADR-0008](../../adr/ADR-0008-northbound-adapter.md) | SmartPVMS 25.2.0 NBI Reference, Issue 03, 2025-11-25. Field mapping, login, documented errors, section 4.2 call limits, `ALERTS_ENABLED` as the shadow switch, and the fixture baseline line `coverage=0/1`. 2026-10-27: after `Grid-connected` maps to `producing`, that line is `version=1 samples_used=1 cells_written=1 coverage=0/1`. The live comparison is pending. |
| [backend/tests/fixtures/northbound/](../../../backend/tests/fixtures/northbound/) | Login, plant list, device list, real-time and historical device data, plant KPI, and `failCode` 305. The login `XSRF-TOKEN` values are placeholders. Not a live capture. |
| [test_northbound_client.py](../../../backend/tests/unit/test_northbound_client.py) | API-account login, token reuse, and retry of transient failures, against those fixtures. |
| [test_northbound_mapping.py](../../../backend/tests/unit/test_northbound_mapping.py) | Fixture payloads mapped onto the source DTOs, with timestamps in UTC. |
| [test_northbound_errors.py](../../../backend/tests/unit/test_northbound_errors.py) | Documented `failCode` and HTTP status mapping to `SourceUnavailableError` or `SourceContractError`. |
| [test_northbound_limiter.py](../../../backend/tests/unit/test_northbound_limiter.py) | In-process limits from section 4.2, including the login window. |
| [test_asset_source_mappings.py](../../../backend/tests/integration/test_asset_source_mappings.py) | Dry-run writes nothing, confirm leaves the mock columns in place, and a northbound sync without `--dry-run` is refused. |
| [test_asset_mapping_routes.py](../../../backend/tests/integration/test_asset_mapping_routes.py) | `GET` and `POST /api/v1/operations/asset-mappings`. |
| [test_analysis_service.py](../../../backend/tests/integration/test_analysis_service.py) | `test_alerts_enabled_gates_the_confirmed_alert`: with `ALERTS_ENABLED` false, two consecutive abnormal cycles store evaluations and a confirmation state and insert no alert. With the flag true, the same fixture opens one alert. |
| [test_northbound_backfill.py](../../../backend/tests/integration/test_northbound_backfill.py) | `backfill --from 2026-09-27T18:30:00+00:00 --to 2026-09-28T18:30:00+00:00` through the fixture client. The reading is stored on the mapped UUID with `source_key=northbound`. The mock columns stay. A second backfill skips the succeeded window. `rebuild-baselines` prints `version=1 samples_used=1 cells_written=1 coverage=0/1` (2026-10-27). The phase-8 record of `samples_used=0 cells_written=0` is the line from before `Grid-connected` mapped to `producing`. |
| [screens.test.tsx](../../../frontend/src/features/assets/screens.test.tsx) | The Asset mappings screen lists confirmed and proposed rows, waits for confirm, and shows the API message on a 409. |
