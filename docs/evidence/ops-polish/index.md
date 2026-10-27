# Ops polish evidence

Screenshots at 1366×768 (light, and dark where relevant), taken on the box
against the dev stack (mock source, replayed 2026-09-28 data).

## Task 1: night heatmap state
- `t1-heatmap-night.png`, `t1-heatmap-night-dark.png`: Heatmap at night with the
  "Outside daylight hours · showing last daylight cycle" notice; inverter-02
  cells are outlined "No data" (no telemetry on the box).
- `t1-overview-night.png`, `t1-overview-night-dark.png`: Overview string matrix
  with the same notice.

## Task 3: Users, Settings, Ingestion, Maintenance, Alert drawer
- `t3-users.png`, `t3-users-dark.png`: dense Users table with filter, inline role
  and switches; `t3-users-edit-drawer.png`: the right-side Edit drawer.
- `t3-settings.png`, `t3-settings-dark.png`: Settings with the category rail and
  one row per key (default under the key, Save on the right).
- `t3-ingestion.png`, `t3-ingestion-dark.png`: KPI strip, run-cycle bar and the
  dense cycle table with per-cycle Details.
- `t3-maintenance-due.png`: Due column; a past due date on an open task shows
  "overdue" in the alarm colour.
- `t3-maintenance-picker.png`, `t3-maintenance-picker-dark.png`: New task drawer
  with the searchable asset picker filtered by "PV1".
- `t3-alert-drawer.png`, `t3-alert-drawer-dark.png`: Alert detail in a right-side
  drawer at `/alerts?alert=<id>` with "Open full page".

## Task 4: 252-string plant (9 × 28)
- `t4-heatmap-252-light.png`, `t4-heatmap-252-dark.png`: written by
  `frontend/e2e/heatmap-252.spec.ts` at 1366×768 from the route-mocked fixture
  `frontend/e2e/fixtures/plant252.ts`. All 252 cells, the 9 inverter labels and
  the 28 column numbers are on screen with no scrolling.

## Task 5: performance ratio and energy lost
Dev data, week of 2026-10-26 (plant time). The "set" shots use example values
entered for the screenshots only (tariff 37 LKR/kWh, DC capacity 2,000 kWp);
neither is a real plant figure, and both were cleared again afterwards.
- `t5-reports-unset.png`: `/reports` with no tariff or capacity. PR and LKR read
  "—" and both hints link to Settings → Economics.
- `t5-reports-set.png`, `t5-reports-set-dark.png`: the same week with both set.
- `t5-overview-performance-unset.png`, `t5-overview-performance.png`,
  `t5-overview-performance-dark.png`: Overview "Performance, last 7 days" card.
- `t5-settings-economics.png`: `/settings#settings-economics`, both values "Not
  set".

## Task 6: grouping, shelving, digest
Dev data. The low_current alert on pv10 was shelved for the screenshots and
expires on its own.
- `t6-alerts-grouped.png`, `t6-alerts-grouped-dark.png`: `/alerts?view=grouped`
  with count, active, first/last seen and the newest status.
- `t6-alerts-list-hides-shelved.png`: the default list without the shelved alert.
- `t6-alerts-list-show-shelved.png`: "Show shelved" ticked, "Shelved until …"
  under the status.
- `t6-alert-shelved-drawer.png`, `t6-alert-shelved-drawer-dark.png`: drawer with
  "Unshelve" and the "Shelved until" row.
- `t6-settings-delivery-mode.png`: Notifications settings with `delivery_mode`.

## Task 7: code splitting
These look the same as before. The point is that they render from lazy chunks.
- `t7-overview-lazy.png`, `t7-overview-lazy-dark.png`: Overview with the
  "Month" yield chart, which loads from `OverviewCharts-*.js` (recharts in
  `CartesianChart-*.js`).
- `t7-heatmap-lazy.png`: `/inverters` from the `HeatmapPage-*.js` chunk.

## Task 8: README
- `t8-string-detail.png`: String detail for pv10 (dev data, 24 h).
- The README screenshots are copies in `docs/screenshots/`.
