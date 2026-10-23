# Phase 7 evidence

Recorded 2026-10-23. Owner: pulindu jayathissa. The UI library decision is [ADR-0007](../../adr/ADR-0007-frontend-stack-and-libraries.md).

Screenshots were taken the same day from `http://localhost:5173` after signing in as `master`. The API was the development process on port 8000 with `SOURCE_ADAPTER=mock`. The report-replay mock was on port 8001. The password is omitted.

| File | What it shows |
|---|---|
| `login.png` | `/login` before a username is entered. Heading **Sign in**, username, password, and the Sign in button. |
| `overview.png` | `/` for Vallibel Dolahena - Plant 1. 252 strings, 214 monitored, 7 open alerts (0 high, 1 medium, 6 low), 0 flags. Last cycle succeeded, 29 September 2026, 11:00–11:10 Asia/Colombo. Plant power 2,659.75 kW at 11:05 that day. Irradiance says **No environment**. The 24-hour timeline says **No alerts in the last 24 hours**. |
| `heatmap.png` | `/inverters` after the grids loaded. The line under the title is "Low below 0.60, high above 1.40." Inverter 01 shows green cells, amber cells with an **Alert** badge, **No baseline** cells, and **Alert Recovered** on `mdb1-inverter-01-pv01`. The top of inverter 02 is in the same frame. |
| `string-detail.png` | `/strings/8f66a20e-cf0b-568a-a83e-3158576711f3`, PV1 on inverter 01, monitoring on. Range **24h**. Baseline level and confidence are none. The page says **No readings in this range**, because that window ended on 23 October 2026 and the newest stored cycle is 29 September. The open alert is `low_current`, medium, open, recovered 29 September 2026, 10:45. No maintenance task. |
| `flags.png` | `/flags`. The confirmation sentence is on the page. The list says **No flags**. |
| `alerts.png` | `/alerts` with status and severity set to All. Seven open rows: six `high_current` at severity low, confirmed 29 September 2026, 11:05, and `mdb1-inverter-01-pv01` `low_current` at severity medium, recovered. |
| `alert-detail.png` | `/alerts/d52eb90b-df6c-4104-bc28-75e184b385a3` for `mdb1-inverter-01-pv12`. First detected 29 September 2026, 10:55. Confirmed and last seen 11:05. Not recovered. Two timeline rows, both `abnormal` / `high_current`, evaluated 14 October 2026, 20:23. Acknowledge, resolution note, Resolve, and Create maintenance task are on the page. |
| `maintenance.png` | `/maintenance`. Status filter All. **No maintenance tasks**. The form is **Create from asset**. |
| `settings.png` | `/settings` as `master`. Detection, baseline, and ingestion, each key with its default help text and a Save button. |
| `ingestion.png` | `/ingestion`. Source health **Reachable**, source time 28 September 2026, 00:03. Recent cycles from 27 August through the succeeded 10-minute windows on 29 September, including partial days with `out_of_range`. Run cycle and Rebuild baselines are on the page. |
| `lighthouse-pwa.json` | Lighthouse 11.7.1, PWA category only, fetched 2026-10-23T13:12:47.590Z against `http://127.0.0.1:4173/` (`npm run preview`). Final displayed URL `http://127.0.0.1:4173/login`. Category score 1. `installable-manifest` score 1. `pwa-cross-browser`, `pwa-page-transitions`, and `pwa-each-page-has-url` have null scores and weight 0, so they do not change the category score. |
| `vitest.log` | `npm test` from `frontend/` on 2026-10-23, start 20:28:51 local time. Vitest 5.0.5. 12 files, 52 tests passed, in 20.15s. The command exited 0. The log also has npm's `devdir` warning. |
| `playwright-missing-password.txt` | A later run of `e2e/operator.spec.ts` with `SEED_MASTER_PASSWORD` unset. It failed with `SEED_MASTER_PASSWORD is required`. `frontend/test-results/.last-run.json` status is `failed`. The HTML report from the earlier `npm run e2e` was not left in `frontend/playwright-report`. |
