# Phase 9 evidence

Recorded 2026-10-27. The plan table assigns this phase to Yasith Nirmal Peiris (part 4, phases 5 and 9). Every commit on `feat/phase-09-notifications` was made by sda2003. Nobody else did the implementation.

The checklist is [checklist.md](checklist.md). Boxes were ticked only after a test or a file in this directory supported them.

## Suites

| Suite | Result | Log |
|---|---|---|
| `uv run pytest -q` from `backend/` | 617 passed, 156 warnings, 362.60s | [backend-pytest.log](backend-pytest.log) |
| `uv run pytest -q` from `mock-fusionsolar/` | 68 passed, 18 warnings, 305.02s | [mock-pytest.log](mock-pytest.log) |
| `npm test` from `frontend/` | 13 files, 58 passed, 11.83s | [frontend-vitest.log](frontend-vitest.log) |
| `npm run e2e` from `frontend/` | 3 passed, 12.0s | [frontend-e2e.log](frontend-e2e.log) |

The previous baseline was backend 591, mock 68, and frontend 55. The JWT `InsecureKeyLengthWarning` is the existing harness secret and is in the backend log.

The browser suite used an API on `127.0.0.1:8002` with `APP_ENV=test`, `SOURCE_ADAPTER=fake`, and `SCHEDULER_ENABLED=false`. Both database URLs pointed at `solaraim_app_test` and `solaraim_telemetry_test`. `SEED_MASTER_PASSWORD` was a throwaway process environment variable and was not written to a file. The first launch failed because the Playwright Chromium binary was missing. After `npx playwright install chromium`, the same suite passed. Port 8000 was already in use by another uvicorn process and was not used. Port 8001 is the compose mock.

## Artifacts

| File | What it shows |
|---|---|
| [received-email.eml](received-email.eml) | Raw message accepted by a local `aiosmtpd` inbox after STARTTLS. From `alerts@example.com` to `phase9-evidence@example.com`. Subject `SolarAIM medium alert on demo-inverter-01-pv02`. |
| [received-email.html](received-email.html) | HTML part of that message. |
| [received-email.png](received-email.png) | That HTML opened in Chromium. |
| [notification-history.txt](notification-history.txt) | One `notification_history` row from `solaraim_app_test`: channel `email`, status `sent`, attempts `1`, empty `last_error`. |
| [settings.png](settings.png) | Settings, signed in as `master`, with recipients, `min_severity`, `notify_recovery`, and **Send test notification**. |
| [alert-detail.png](alert-detail.png) | Alert `25da81b0-9374-4ba3-9a88-f737eefa81fe` with delivery status `sent`. |

The message was not relayed. `SMTP_HOST` on the API process was empty.

## Decision

Notification channels beyond email is closed on 2026-10-27, phase 9: email only; the channel interface allows more later. No new ADR. The local `plans/00-decisions.md` row was moved from Open decisions to Closed decisions. `plans/` is gitignored, so that file is not in the commit. This index is the committed record.

## Deviations

- `run_ingestion_window` subscribes `NotificationService.on_confirmed` beside `AlertService.on_confirmed`. Detection, analysis, and alert logic were not changed.
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, and `FRONTEND_BASE_URL` are settings. Credentials are redacted in logs and stripped from stored errors.
- The retry job id is `notification-retry`, every 5 minutes. `reschedule` does not change it. There is no exponential delay. The fifth failed attempt sets `failed`.
- `notifications.recipients`, `notifications.min_severity`, and `notifications.notify_recovery` use the existing configuration routes.
- Recovery email is not implemented. `notifications.notify_recovery` is stored and defaults to false. Analysis still calls `mark_recovered` and does not emit a recovery event.
- `POST /api/v1/operations/test-notification` does not write `notification_history`, because `alert_id` is required.
- Application revision is `0004`. The scheduler unit test expects two jobs.
- `frontend/e2e/acknowledge.spec.ts` now returns an empty delivery list. That spec mocks every `/api/v1` call, and alert detail now requests deliveries.

## Handoff to Phase 10

What exists:

- `NotificationChannel.send(message) -> DeliveryResult` and `EmailChannel` (STARTTLS, then login when `SMTP_USER` is non-empty). An empty host or from address does not connect.
- `notification_history` in the application database, revision `0004`. The repository only appends and updates status.
- On `ConfirmedAlertEvent`, one `pending` row per recipient at or above `notifications.min_severity`, then one synchronous attempt. A failure stays `pending`. The handler does not raise on an SMTP failure, and it does not commit. The cycle commits later.
- The only production subscription is in `run_ingestion_window`. HTTP run-cycle and the test demo scenario use that helper. CLI `run-cycle` and `backfill` do not evaluate, so they do not email.
- `ALERTS_ENABLED=false` does not publish the event, so it produces no mail. A flag does not publish it. A refresh does not publish it.
- Retry every 5 minutes, maximum 5 attempts, then `failed`.
- `GET /api/v1/alerts/{alert_id}/notifications`, configuration category `notifications`, and `POST /api/v1/operations/test-notification`. The dashboard shows delivery status and edits recipients and minimum severity.

Deferred:

- Recovery email. Do not add a recovery event unless a later phase asks for it. `notifications.notify_recovery` is unused.
- Channels other than email. A new channel needs a migration that extends `ck_notification_history_channel` (`channel IN ('email')`).

Phase 10's optional `receive_alert_emails`:

- `NotificationService` loads recipients only from `system_configuration` key `notifications.recipients` (`_recipients`). Phase 10 can extend that loader. The phase file says the recipient list becomes the union of the configured addresses and users who opted in.
- `min_severity` stays a global configuration value.
- `users.email` is already a nullable unique column. Opt-in needs a stored preference and a non-null address. This phase did not add that column or preference.

Limitations:

- Status values are only `pending`, `sent`, and `failed`. A timeout is a failure and stays `pending` until the attempt cap, so a message that was accepted after the client timed out can be sent again.
- If the SMTP server accepts the message and the cycle transaction later rolls back, the message has gone out and the history row has not been kept.
