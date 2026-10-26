# Phase 10 checklist

Boxes are ticked only when a test or a file in this directory supports them. The phase file is `plans/phases/phase-10-rbac.md`.

## Inherited decisions

- [x] ADR-0009 stays in force: argon2-cffi `PasswordHasher()` defaults, HS256, 12-hour access token (`JWT_EXPIRES_MINUTES` default 720), no refresh token, no denylist. Logout is client-side. A copied token keeps working until `exp`.
- [x] The access token gains a `role` claim. There is still no denylist, so a role change does not revoke a token already issued. That token keeps the role it was signed with until `exp`. `GET /auth/me` reports that token role and its permissions. The account must sign in again to receive the new role. Documented in the user guide and in this phase's index.

## Inputs from phase 9

- [x] `GET /api/v1/alerts/{alert_id}/notifications` is covered by the matrix (`view`).
- [x] `GET /api/v1/configuration/notifications` is covered by the matrix (`view`). `PUT` of that category is `edit_configuration`.
- [x] `POST /api/v1/operations/test-notification` is covered by the matrix (`run_operations`, Administrator only).
- [x] The settings screen for recipients and minimum severity uses `edit_configuration` instead of username `master`.

## Tasks

- [x] **1. Migration and models.** Tables `roles` and `user_roles`. A user has exactly one role. Seed Administrator, Operator, and Viewer. Existing users, including master, become Administrator. Application revision `0005`. Test: migration on a database that already has a user.
- [x] **2. Permission matrix and dependency.** `app/services/auth/permissions.py`. Test: every permission for every role. An unknown permission raises when `require_permission` is called, which is import time for a route module.
- [x] **3. Route annotations.** `require_permission` on every route. Health and `POST /api/v1/auth/login` are exempt. Read routes require `view`, except asset-mapping reads, which stay `run_operations` (see deviations). Test: the sweep enumerates every route. Viewer gets 403 on writes. Operator cannot edit configuration.
- [x] **4. Token and `me`.** JWT `role` claim. `GET /auth/me` returns role and permissions. Test: the claim is present. An old token keeps its old role until expiry.
- [x] **5. User administration and password change.** `GET/POST /users`, `PATCH /users/{id}` (role, active), `POST /users/{id}/reset-password`, `POST /auth/change-password`. Forced-change flag. Audit rows for user and role changes. Test: admin-only, the flag, and the audit rows.
- [x] **6. Dashboard.** Admin users screen. The UI hides actions the role lacks. A 403 shows a toast. Username `master` is no longer the settings check. Test: component tests for Administrator, Operator, and Viewer. Playwright: a Viewer sees no action buttons.
- [x] **7. Docs.** User guide section for roles and the admin how-to. `docs/openapi.json` and `docs/api.md` match the API.

## Optional

- [x] **Per-user `receive_alert_emails`.** Recipients are the union of `notifications.recipients` and active users who opted in and have an email. `NotificationService._recipients` is the only notification-service change. Tested.

## Acceptance

- [x] The route sweep passes.
- [x] Viewer, Operator, and Administrator match the matrix in the API and the UI.
- [x] The existing master user still logs in and is Administrator.
- [x] Services under `app/services/*` other than `auth` are unchanged, except `NotificationService._recipients`.

## Planned deviations

- Listing and confirming asset mappings stay on `run_operations`. The matrix groups asset mappings with administrator operations, not with the view row. `GET /operations/source-health` uses `view` so a Viewer can read ingestion health. The run, rebuild, and sync actions stay `run_operations`.
- `GET /auth/me`, `POST /auth/logout`, and `POST /auth/change-password` declare `view`, which every role has. Login and the two health routes stay exempt.
- `python -m app.cli create-user` assigns Administrator. The command has no role flag, and phase 6 accounts could call every write route. The admin API is how an Operator or a Viewer is created.
- A password must be non-blank and at most 128 characters. The phase file does not set a length.
- While `must_change_password` is set, every permission-checked route except `GET /auth/me`, `POST /auth/logout`, and `POST /auth/change-password` returns 403 `password_change_required`.
- `plans/00-decisions.md` is not edited. No fixed decision changed. The role-claim trade-off is recorded on ADR-0009 and in this directory.
