# Modern industrial pass: screenshots

Branch `feat/ui-hmi`. All at 1366×768 against the local dev stack (backend :8000, mock FusionSolar :8001,
vite :5173), signed in as a local Administrator. No console errors on any page. Data comes from the mock
FusionSolar source, which replays the same daily profile each day, so deltas of "= 0 vs yest." are real
(26 and 27 Oct rows are identical in the telemetry DB), not placeholders.

Main set: 28 Oct 2026, 00:03–00:04 (Asia/Colombo), code at 81dba06. The later commit 0a031fb changes only
ARIA roles, nothing visible. Before taking it, a real ingestion backfill
(`app.cli backfill`, mock adapter) ran up to the current time, so the header honestly reads
"Live · updated N s ago". It is counted every second from the last succeeded cycle's `finished_at`.
Because the shots are just after midnight, the new day has no readings yet. The power and yield charts therefore
say "No power readings for this day" (true, existing behaviour).

| Page | Light | Dark |
| --- | --- | --- |
| Login | [login.png](login.png) | — |
| Overview | [overview.png](overview.png) | [overview-dark.png](overview-dark.png) |
| Heatmap | [heatmap.png](heatmap.png) | [heatmap-dark.png](heatmap-dark.png) |
| Alerts | [alerts.png](alerts.png) | [alerts-dark.png](alerts-dark.png) |
| Maintenance | [maintenance.png](maintenance.png) | [maintenance-dark.png](maintenance-dark.png) |
| Maintenance, New task drawer open | [maintenance-drawer.png](maintenance-drawer.png) | [maintenance-drawer-dark.png](maintenance-drawer-dark.png) |
| Command palette (Ctrl+K) | [palette.png](palette.png) | [palette-dark.png](palette-dark.png) |
| Flags | [flags.png](flags.png) | — |
| System / Ingestion | [ingestion.png](ingestion.png) | — |

## Supplementary (before midnight, earlier code)

| Shot | Taken (Asia/Colombo) | Code | Shows |
| --- | --- | --- | --- |
| [supp-2347-chart-hover.png](supp-2347-chart-hover.png) | 27 Oct 23:47 | steps 4–5 (61e9c73/ff297cf) | Power chart gradient and hover tooltip with the day's readings |
| [supp-2356-overview-dark.png](supp-2356-overview-dark.png) | 27 Oct 23:56 | step 7 (c9b7451) | Dark Overview with populated charts and sparklines; before the step 9 alarms panel fix |

No expected-power line is drawn because there is no plant-level expected source, and all 56 strings lack a baseline.
