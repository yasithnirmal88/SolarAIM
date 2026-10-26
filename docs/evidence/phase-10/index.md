# Phase 10 evidence

Recorded 2026-10-27. The plan table assigns this phase to asjath17 (part 5, phases 6 and 10). Every commit on `feat/phase-10-roles` was made by sda2003. Nobody else did the implementation.

The checklist is [checklist.md](checklist.md). Boxes were ticked only after a test or a file in this directory supported them.

## Permission matrix

The matrix is `backend/app/services/auth/permissions.py`. An unknown permission raises when `require_permission` is called. An unknown role has no permissions.

| Permission | Administrator | Operator | Viewer |
|---|---|---|---|
| `view` | yes | yes | yes |
| `acknowledge_alerts` | yes | yes | no |
| `resolve_alerts` | yes | yes | no |
| `manage_maintenance` | yes | yes | no |
| `toggle_monitored` | yes | yes | no |
| `edit_configuration` | yes | no | no |
| `run_operations` | yes | no | no |
| `manage_users` | yes | no | no |

## Route sweep

[route-sweep.txt](route-sweep.txt) is `test_every_route_declares_a_permission` with `APP_ENV=development`. Login and `GET /health/live` and `GET /health/ready` are absent because they are exempt. `POST /api/v1/operations/demo-scenario` is absent there and is `run_operations` when `APP_ENV=test`.

Reads use `view`. `GET /api/v1/operations/asset-mappings` stays `run_operations`. `GET /api/v1/operations/source-health` is `view`. `POST /api/v1/operations/test-notification` is `run_operations`. `GET /api/v1/alerts/{alert_id}/notifications` is `view`. Configuration GET is `view` and PUT is `edit_configuration`.

## Suites

| Suite | Result | Log |
|---|---|---|
| `uv run pytest -q` from `backend/` | 626 passed, 171 warnings, 403.21s | [backend-pytest.log](backend-pytest.log) |
| `uv run pytest -q` from `mock-fusionsolar/` | 68 passed, 18 warnings, 306.56s | [mock-pytest.log](mock-pytest.log) |
| `npm test` from `frontend/` | 15 files, 69 passed, 14.57s | [frontend-vitest.log](frontend-vitest.log) |
| `npm run e2e` from `frontend/` | 6 passed, 11.4s | [frontend-e2e.log](frontend-e2e.log) |

The previous baseline was backend 617, mock 68, frontend 58, and e2e 3 passed. The JWT `InsecureKeyLengthWarning` is the existing harness secret and is in the backend log.

The browser suite used an API on `127.0.0.1:8002` with `APP_ENV=test`, `SOURCE_ADAPTER=fake`, and `SCHEDULER_ENABLED=false`. Both database URLs pointed at `solaraim_app_test` and `solaraim_telemetry_test`. `SEED_MASTER_PASSWORD` was a throwaway process environment variable and was not written to a file. Port 8000 was already in use and was not used. Port 8001 is the compose mock. The log keeps the six passing lines from that run.

`solaraim_app` and `solaraim_telemetry` were still at Alembic `0002` after the suites. Telemetry counts were unchanged: `string_readings` 1,511,018; `inverter_readings` 54,211; `environment_readings` 8,846; `plant_readings` 8,987.

## Screenshots

Taken from `http://localhost:5173` against the test API on port 8002.

| File | Role |
|---|---|
| [administrator-overview.png](administrator-overview.png) | Administrator (`master`) on the overview |
| [administrator-users.png](administrator-users.png) | Administrator on Users |
| [operator-overview.png](operator-overview.png) | Operator on the overview, without Users or Asset mappings |
| [viewer-overview.png](viewer-overview.png) | Viewer on the overview |
| [viewer-settings.png](viewer-settings.png) | Viewer on Settings, with no Save and no test-notification button |

## Deviations

- Asset-mapping reads stay on `run_operations`. The matrix groups asset mappings with administrator operations. `GET /operations/source-health` uses `view`.
- `GET /auth/me`, `POST /auth/logout`, and `POST /auth/change-password` declare `view`. Login and the two health routes stay exempt.
- `python -m app.cli create-user` assigns Administrator. Operator and Viewer accounts are created with `POST /api/v1/users`.
- A password must be non-blank and at most 128 characters.
- While `must_change_password` is set, every permission-checked route except `GET /auth/me`, `POST /auth/logout`, and `POST /auth/change-password` returns 403 `password_change_required`. A wrong current password on the change is 400, so the client does not clear the session.
- `plans/00-decisions.md` was not edited. The role-claim trade-off is on ADR-0009 and in this directory.
- `receive_alert_emails` was implemented. It was not deferred. Recipients are the union of `notifications.recipients` and active opted-in users with an email. `NotificationService._recipients` is the only notification-service change.

## Handoff to Phase 11

Write actions in the UI are gated by `permissions` on `GET /api/v1/auth/me`. `useCan` and `canEditConfiguration` in `frontend/src/features/auth/permissions.ts` read that list. The username is not a permission. Buttons the role lacks are not rendered: Acknowledge, Resolve, Create maintenance task, Create task, Start, Complete, the Monitored switch, Save, Send test notification, Run cycle, Rebuild baselines, and Confirm on asset mappings. The nav omits Asset mappings without `run_operations` and Users without `manage_users`. A 403 shows one red toast in the API client. The message `password_change_required` does not toast. It replaces the page with the change-password form and keeps Log out.

Offline mode must keep those write actions disabled. The service worker still precaches the app shell only. `runtimeCaching` in `frontend/pwa.ts` is empty. Do not cache `/api/v1`. The runtime-cache comment is in `frontend/vite.config.ts`.

Key any per-user cache on the token `sub`, which is the user id returned by `GET /api/v1/auth/me`. Do not key it on the role alone. There is no denylist. A role change does not replace a token already issued. That token keeps its old role until `exp`, and `/auth/me` reports that role. The account signs in again to receive the new role.

Deferred:

- Recovery email is still not sent. `notifications.notify_recovery` is stored and unused.
- A user cannot edit their own email. An administrator sets email only when creating the account.
- Custom roles, per-plant permissions, and SSO stay out of scope.
- Logout still does not revoke the token.
