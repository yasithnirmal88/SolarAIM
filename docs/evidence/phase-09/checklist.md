# Phase 9 checklist

Written before implementation on 2026-10-27. Boxes were ticked the same day, only after a test or a saved artifact supported them. The phase file is `plans/phases/phase-09-notifications.md`. The closed decision is in the local `plans/00-decisions.md`. That folder is gitignored, so the committed record is `index.md`.

## Open decision this phase owns

- [x] Notification channels beyond email. Resolve as closed on 2026-10-27, phase 9: email only; the channel interface allows more later. Update `plans/00-decisions.md`. No new ADR.

## Inputs inherited from phase 5 and phase 8

- `ConfirmedAlertEvent` (`string_id`, `fingerprint`, `severity`, `cycle_id`, `first_detected_at`, `confirmed_at`) and a per-call `EventDispatcher` in `backend/app/core/events.py`. There is no global dispatcher.
- The only production subscription is in `run_ingestion_window` (`backend/app/scheduler/jobs.py`): it subscribes `AlertService.on_confirmed`, then evaluates. HTTP `run-cycle` and the test demo scenario use that helper. CLI `run-cycle` and `backfill` do not evaluate.
- Analysis publishes `ConfirmedAlertEvent` only when `alerts_enabled` is true (`ALERTS_ENABLED`, default true). `false` is phase 8 shadow mode and must produce no mail. A refresh does not publish. Recovery calls `AlertService.mark_recovered` directly. There is no recovery event.
- Confirmed-alert rule from `plans/04-detection-rules.md` sections 5 and 6: one event per transition into `confirmed`. Flags are never notified. Thresholds stay [ADR-0006](../../adr/ADR-0006-detection-thresholds.md). Shadow mode stays [ADR-0008](../../adr/ADR-0008-northbound-adapter.md).
- Recipients and `notifications.min_severity` live in `system_configuration`. Secrets stay in the environment, not in that table.

## Planned deviations

- One subscribe call in `run_ingestion_window`, beside `AlertService.on_confirmed`. That is the allowed wiring deviation. Detection, analysis, and alert logic stay as they are.
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, and `FRONTEND_BASE_URL` are `Settings` fields. SMTP credentials are secrets and cannot live in `system_configuration`.
- The retry job is registered in `backend/app/scheduler/runner.py` on a fixed 5-minute interval. `reschedule` does not change it. Five minutes is the backoff. There is no exponential delay.
- `notifications.recipients`, `notifications.min_severity`, and `notifications.notify_recovery` are added to the existing configuration allow-list. `GET` and `PUT /api/v1/configuration/notifications/...` stay the current routes.
- Recovery email is not implemented. `notifications.notify_recovery` defaults to false. No recovery event is added to analysis. The handoff records this as deferred.
- `notification_history.alert_id` is required. `POST /operations/test-notification` does not write a history row, because a test message has no alert.
- The SMTP password is added to the logging redaction list. The channel also strips credentials from stored and logged errors itself.
- Application revision is `0004`, the next revision after `0003`.
- The scheduler unit test that counted one job is updated to expect the retry job as well.

## Tasks

- [x] **1. Table and repository.** Application migration `0004` for `notification_history` (alert id, channel, recipient, status `pending`/`sent`/`failed`, attempts, sanitised last error, timestamps). Repository append and update-status only. Test: constraints.
- [x] **2. Channel interface and email channel.** `NotificationChannel.send(message) -> DeliveryResult`. `EmailChannel` from `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, STARTTLS via `smtplib`. Credentials never logged. Test: local `aiosmtpd` server, headers and body, TLS honoured.
- [x] **3. Service and event subscription.** On a confirmed event, one `pending` row per recipient filtered by `min_severity`, one synchronous attempt, failure stays `pending` with the error. Subscribe where `on_confirmed` is registered. Test: one row per recipient; a refresh produces nothing; the recovery flag does not send mail.
- [x] **4. Retry job.** Scheduler job every 5 minutes, up to 5 attempts, then `failed`. Test: attempt counting and final state.
- [x] **5. API and dashboard.** `GET /alerts/{id}/notifications`, `GET /configuration/notifications` (update through the existing configuration route), `POST /operations/test-notification`. Alert detail shows delivery status. Settings edits recipients and minimum severity, with a test-notification button. Test: route tests and frontend component tests. `docs/openapi.json` and `docs/api.md` stay in sync.
- [x] **6. Docs.** User-guide section on configuring email. `.env.example` entries. `backend/README.md` environment rows.

## Tests named by the phase

- [x] Unit: template rendering.
- [x] Unit: recipient filtering by severity.
- [x] Unit: credentials never logged.
- [x] Integration: local SMTP server (`aiosmtpd`).
- [x] Integration: retry job.
- [x] Integration: event to history.
- [x] Integration: a flag produces no mail.
- [x] Integration: `ALERTS_ENABLED=false` produces no mail.
- [x] Integration: a refresh produces no mail.
- [x] Frontend component tests for the new UI.

## Completion criteria

- [x] A confirmed alert results in one email per recipient with the correct content.
- [x] A flag never sends mail.
- [x] Delivery failures are visible on the alert detail screen and are retried.
- [x] Detection and alert code paths are unchanged apart from the documented wiring line.

## Evidence

- [x] Received test email captured by `aiosmtpd` (raw message saved; screenshot if it can be rendered).
- [x] `notification_history` extract from the test database.
- [x] Settings screen screenshot, if the test-mode stack is up.
- [x] Alert-detail delivery screenshot, if the test-mode stack is up.
- [x] Pytest and frontend logs under `docs/evidence/phase-09/`.
- [x] Contribution log entry: phase owner from the plan table, implementation committed by sda2003.
- [x] Handoff to phase 10 in `docs/evidence/phase-09/index.md`.
