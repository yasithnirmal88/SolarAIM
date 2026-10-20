# Phase 6 evidence

Recorded 2026-10-21. Owner: asjath17. TimescaleDB is `infra-db-1` on host port 5433. The mock process was not running. The password and token decision is [ADR-0009](../../adr/ADR-0009-jwt-and-password-hashing.md).

| File | What it shows |
|---|---|
| `pytest.log` | `uv run pytest --tb=line` from `backend/` on 2026-10-21, with `POSTGRES_PORT=5433`. 524 collected. 1 failed, 523 passed, 133 warnings, in 267.08s. The failure is `tests/unit/test_auth.py::test_issue_and_decode_token_round_trip`. That test signs a token at 2026-10-15 12:00 UTC, so `exp` is 2026-10-16 00:00 UTC. Decode uses the wall clock. On this day PyJWT raised `ExpiredSignatureError`, which the service maps to `TokenError`. The log also records PyJWT `InsecureKeyLengthWarning`: the harness `JWT_SECRET` (`test-jwt-secret`) is 15 bytes. |
| `curl.txt` | `curl.exe` against `http://127.0.0.1:8000` on 2026-10-21. The server used `solaraim_app_test` and `solaraim_telemetry_test`, `SOURCE_ADAPTER=fake`, and `SCHEDULER_ENABLED=false`. The master user was seeded on that test database. The password is omitted and `access_token` is redacted. Login returned 200 with `token_type` `bearer` and `expires_at` `2026-10-21T07:16:12.322981Z`. `GET /api/v1/plants` returned 200 and one plant, `vallibel-dolahena-plant-1`. One open `low_current` alert was inserted on `mdb1-inverter-01-pv01` (`8f66a20e-cf0b-568a-a83e-3158576711f3`) so acknowledge had a target. `POST /api/v1/alerts/19cce6e5-544f-4063-b548-16663efbe977/acknowledge` returned 200 and `status` `acknowledged`. `POST /api/v1/operations/run-cycle` for `2026-09-28T07:30:00+00:00` returned 200, `status` `succeeded`, 12 stored, 0 rejected, and evaluation `ineligible` 56. |
| `openapi-docs.html` | `GET /docs` from that server, 200, the Swagger UI page. It loads `/openapi.json`. |
| `openapi-docs.png` | The same `/docs` page after Swagger UI finished loading. The header is FastAPI 0.1.0, OAS 3.1, with the auth tag text and the example login. |
