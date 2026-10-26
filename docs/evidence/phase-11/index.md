# Phase 11 evidence

Recorded 2026-10-27. The plan table assigns this phase to pulindu jayathissa (part 6, phases 7 and 11). Every commit was made by sda2003. Nobody else did the implementation.

Offline read mode for the installed dashboard. After one signed-in session the app opens offline, shows the last overview, heatmap, flags, alerts list, and maintenance list, and marks them stale. Writes stay disabled. Logout deletes the saved data.

## Checklist

[checklist.md](checklist.md)

## Suites

| Suite | Result | Log |
|---|---|---|
| Backend `uv run pytest -q` | 626 passed, 170 warnings, 406.99s | [backend-pytest.log](backend-pytest.log) |
| Mock `uv run pytest -q` | 68 passed, 18 warnings, 304.99s | [mock-pytest.log](mock-pytest.log) |
| Frontend `npm test` | 18 files, 82 passed | [frontend-unit.log](frontend-unit.log) |
| Frontend `npm run e2e` | 8 passed (33.8s), including the two offline tests | [frontend-e2e.log](frontend-e2e.log) |

The browser suite used an API on `127.0.0.1:8002` with `APP_ENV=test`, `SOURCE_ADAPTER=fake`, and `SCHEDULER_ENABLED=false`. Both database URLs pointed at `solaraim_app_test` and `solaraim_telemetry_test`. `CORS_ORIGINS` included `http://127.0.0.1:4173`. `SEED_MASTER_PASSWORD` was a throwaway process environment variable and was not written to a file. Port 8000 was already taken and was not used. Port 8001 is the compose mock. The signed-in specs used `npm run dev` on port 5173. The offline specs used `vite preview` on `http://127.0.0.1:4173` so the production service worker was registered.

## Screenshots

Taken from `http://127.0.0.1:4173` after `context.setOffline(true)`, against the test API on port 8002.

| File | What it shows |
|---|---|
| [offline-overview.png](offline-overview.png) | Overview with the banner `Offline - showing data from 04:13`. |
| [offline-heatmap.png](offline-heatmap.png) | Heatmap grid while offline, same banner. |
| [offline-flags.png](offline-flags.png) | Flags list while offline, same banner. |
| [offline-alerts.png](offline-alerts.png) | Cached alerts list while offline, same banner. |
| [offline-maintenance.png](offline-maintenance.png) | Maintenance list while offline. Create task is disabled. |
| [offline-login-after-logout.png](offline-login-after-logout.png) | Sign-in page only, after logout, reloaded offline. No banner and no overview. |

## Lighthouse

[lighthouse-pwa.json](lighthouse-pwa.json). Lighthouse 11.7.1, PWA category only, fetched against `http://127.0.0.1:4173/` (`vite preview`). Final displayed URL `http://127.0.0.1:4173/login`. Category score 1. `installable-manifest` score 1. `runWarnings` is empty.

## Deviations

- `GET /api/v1/auth/me` is in the IndexedDB query cache and not in the service-worker cache. The account refetch fails offline, and Settings uses the cached account so Save stays visible and disabled.
- The plant list and detection settings are persisted with the overview and the heatmap.
- The service worker also keeps other successful `GET /api/v1` responses for 24 hours, except `/auth/*` and `/operations/*`. The last-10 string cap applies to IndexedDB.
- The cache key is a URL with `solaraim_user`, because Workbox stores the key as a `Request`.
- Mutations are not persisted. Offline writes, background sync, and push are not implemented.
- No backend change.

## Project status after Phase 11

Phases 1 through 11 are complete. The app is a modular monolith: FastAPI, in-process scheduler, two PostgreSQL databases, report replay through `mock-fusionsolar`, detection with two-cycle confirmation, email on a confirmed alert, role-gated API and dashboard, and an installable dashboard that can show the last signed-in read screens while offline.

Still deferred:

- No live FusionSolar Northbound call has been made. The adapter and the field mapping are from the SmartPVMS 25.2.0 NBI reference and are tested with fixtures. The live baseline comparison is pending. `sync-assets` for `northbound` still requires `--dry-run`. `ALERTS_ENABLED` does not turn itself back on.
- Telemetry retention and compression are still an open decision and were not planned.
- Recovery email is not sent. `notifications.notify_recovery` is stored and unused. Analysis sets `recovered_at` and does not emit a recovery event.
- Channels other than email are not implemented.
- CLI `run-cycle` and `backfill` do not evaluate, so they do not email. `min_severity` stays global.
- A user cannot edit their own email. An administrator sets email only when creating the account.
- Custom roles, per-plant permissions, and SSO are out of scope.
- Logout does not revoke the token. There is no denylist. A role change does not replace a token already issued.
- Offline writes, background sync, and push notifications are out of scope. A failed write is not queued for later.
