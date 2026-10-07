# Phase 1 evidence

Recorded 2026-09-29 from the local TimescaleDB container (`infra-db-1`, host port 5433).

| File | What it shows |
|---|---|
| `migrate-and-seed.log` | Alembic upgrade `0001` on `solaraim_app` and `solaraim_telemetry`, the table lists, the three hypertables, and the seed summary plus an idempotent rerun. |
| `pytest.log` | `uv run pytest -q`: 87 passed. Also records the earlier run's teardown error in the telemetry migration test, its cause, and the fix. |
