# Phase 3 evidence

Recorded 2026-10-08. Mock started with uvicorn on `127.0.0.1:8001` from `mock-fusionsolar/`, using the 2026-09-28 reports. TimescaleDB is `infra-db-1` on host port 5433. Owner: W.A.A. Kavindu Gimhan.

| File | What it shows |
|---|---|
| `ingestion-cycles.log` | Seven `succeeded` cycles after one hour of the mock at x60. The anchor window is 09:50–10:00 Asia/Colombo. The next six windows are 10:00–11:00. Each stored 62 readings and rejected none. Also lists the inverter status texts in the loaded report day. |
| `rejected-rows.log` | Rejection totals for that hour and after `backfill --days 28`. Every cycle rejected 0. String `quality` is `ok`. Inverter rows are `producing` or `standby`. |
| `backfill.log` | `uv run python -m app.cli backfill --days 28`, then the same command again. The first run stored 28 day windows, all `succeeded`. The second run skipped all 28. |
| `pytest.log` | `uv run pytest` from `backend/`: 176 passed, 1 failed. The failure expects both Alembic revisions to be `0001`; telemetry head is `0002`. |

The hour was produced by calling the scheduler job twice around 62 seconds at clock speed 60. The wall-clock job interval is 10 minutes, so APScheduler itself was not left running for that hour.
