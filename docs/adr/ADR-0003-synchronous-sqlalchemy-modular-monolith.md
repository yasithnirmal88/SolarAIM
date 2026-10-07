# ADR-0003: Synchronous SQLAlchemy and modular monolith
Date: 2026-09-29   Status: accepted
## Context
SolarAIM is one plant-monitoring backend. The fixed stack is Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, Psycopg 3, and APScheduler, packaged with uv. The process must stay small enough for a student team to run with Docker Compose. Detection, alerts, and the API share one database session model and must not grow a broker or a second deployable service in the core phases.
## Decision
We choose one FastAPI process. Sessions are synchronous SQLAlchemy sessions. Routes and repositories call them directly. APScheduler will run in-process when a later phase turns `SCHEDULER_ENABLED` on; the Phase 1 default is false. Layering stays API, then service, then repository, then database. Business rules stay out of routes, models, and repositories.
## Alternatives considered
- Several services with a message broker. Rejected: the fixed decisions forbid microservices, brokers, Celery, and Kubernetes, and the team would own network failures it does not need for one plant.
- Asynchronous SQLAlchemy sessions. Rejected: the stack decision is synchronous sessions, and the Phase 1 repositories and tests are written against that session API.
- A separate worker process for cycles. Rejected for the core: the scheduler belongs in the same process, and it stays disabled until ingestion exists.
## Consequences
- A request holds one session and releases it when the request ends. Session dependencies roll the transaction back on error.
- There is no out-of-process job queue. A later phase that needs work outside the request uses the in-process scheduler.
- Services must stay free of FastAPI. Phase 1 only needs the asset and configuration areas the seed and settings touch; other service packages are not created.
## Evidence (links to tests, scripts, data tables)
- `backend/app/main.py` builds the FastAPI app and does not start a worker.
- `backend/app/database/application.py` and `backend/app/database/telemetry.py` expose synchronous session factories.
- `backend/tests/integration/test_database_sessions.py` checks independent sessions and rollback.
- `plans/00-decisions.md` records the architecture and stack decisions this ADR accepts.
