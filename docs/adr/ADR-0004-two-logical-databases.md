# ADR-0004: Two logical databases, no cross-database foreign keys
Date: 2026-09-29   Status: accepted
## Context
Application data (assets, users, cycles, baselines, alerts) is ordinary relational state. Telemetry is a time series that must live in TimescaleDB hypertables partitioned on `observed_at`. Local development runs one TimescaleDB container. Hypertable unique indexes must include the partition column, and a foreign key cannot point from one PostgreSQL database at a table in another.
## Decision
We choose two logical databases on that one server: `solaraim_app` and `solaraim_telemetry` (tests use `solaraim_app_test` and `solaraim_telemetry_test`). Each database has its own SQLAlchemy base, engine, session factory, and Alembic environment. Telemetry stores `string_id`, `inverter_id`, `plant_id`, and `ingestion_cycle_id` as UUIDs with no foreign keys. Identity for a reading is `(observed_at, source_key, asset id)`, which keeps the partition column inside every unique key.
## Alternatives considered
- One database with two schemas. Rejected: a bad migration or a retention change on telemetry would share a catalog and a backup with the application tables, and the plan requires two logical databases.
- Foreign keys from telemetry back to assets via `postgres_fdw` or triggers. Rejected: cross-database foreign keys are forbidden, and they would couple hypertable writes to the application database.
- Plain PostgreSQL tables for telemetry, without hypertables. Rejected: the telemetry store is TimescaleDB, and the migration fails on purpose when the extension is missing.
## Consequences
- Referential integrity from a reading to its string, inverter, plant, or cycle is the application's job. Repositories do not join across engines.
- Schema changes ship as two migrations. `uv run alembic -c alembic.app.ini upgrade head` and `uv run alembic -c alembic.telemetry.ini upgrade head` are both required.
- Dropping and recreating hypertables invalidates open connections that still name the old relations. The Phase 1 truncation fixture hits that after the "database without TimescaleDB" test.
- No retention or compression policy is created. That decision stays unplanned and is called out for Phase 3.
## Evidence (links to tests, scripts, data tables)
- `infra/postgres/init.sql` creates the four databases.
- `infra/docker-compose.yml` runs `timescale/timescaledb:2.17.2-pg16`.
- `backend/migrations/application/versions/0001_create_application_tables.py` and `backend/migrations/telemetry/versions/0001_create_telemetry_tables.py`.
- `backend/tests/integration/test_application_migration.py` and `backend/tests/integration/test_telemetry_migration.py`.
- `docs/evidence/phase-01/migrate-and-seed.log` shows upgrade `0001` on both stores and the three hypertables.
