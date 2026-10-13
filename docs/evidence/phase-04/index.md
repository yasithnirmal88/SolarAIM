# Phase 4 evidence

Recorded 2026-10-13. Owner: W.A.A. Kavindu Gimhan. TimescaleDB is `infra-db-1` on host port 5433. The backfill log is from 2026-10-09. The parameter study and the rebuild log are from 2026-10-12. The pytest log and `lookup-timing.log` are from 2026-10-13. The parameter choice is [ADR-0005](../../adr/ADR-0005-baseline-parameters.md).

| File | What it shows |
|---|---|
| `backfill.log` | `uv run python -m app.cli backfill --from 2026-08-27 --to 2026-09-28` against the real reports. 32 local days, 2026-08-27 through 2026-09-27. 10 cycles `succeeded`, 22 `partial`, 6,890 readings rejected. Lines missing from the console scrollback were copied from `ingestion_cycles`. Also the per-inverter string and `monitored` counts after `sync-assets` (`created=203 updated=58 unchanged=1`). |
| `rebuild-baselines.log` | `uv run python -m app.cli rebuild-baselines` with the ADR-0005 defaults. Version 1, 939,642 samples, 44,697 cells, string-level coverage 214/214, `insufficient` empty. |
| `parameter-study.md` | Bucket widths 50, 100, and 200 W/m2 against minimum samples 6, 12, and 24, built in memory from the same samples. The script wrote nothing to either database. |
| `pytest.log` | `uv run pytest` from `backend/` on 2026-10-13: 236 passed in 135.82s. |
| `lookup-timing.log` | Version 1 snapshot load 2.924 seconds, then 10,051 `expected` calls in 0.372 seconds (37.0 microseconds each): 8,981 `string` (6,199 `high`, 2,782 `medium`), 642 `neighbour`, 428 `InsufficientBaseline`. Also the store counts, `alerts=0`, 252 strings with readings, and the eight 0 A daylight strings. |
