# Ops polish (feat/ops-polish)

Notes for the operations-polish pass: what changed, and the facts behind it.

## 1. Night / no-daylight heatmap state

`GET /api/v1/plants/{id}/string-snapshot` feeds the Heatmap and the Overview
string matrix (the old `/latest` route is unchanged and still feeds the
ranking and KPI tiles).

* `state = live`: at least one latest reading has a deviation ratio.
* `state = last_daylight`: no latest reading can be judged. `reason` is
  `outside_daylight` when the irradiance at the latest reading is missing or
  below `EVAL_MIN_IRRADIANCE_W_M2` (200 W/m², the detection gate), else
  `no_baseline_for_hour`. The items are the most recent timestamp within
  7 days with irradiance at or above that gate where a baseline cell (string,
  inverter or plant level) gives a ratio; `as_of` is that time.
* `state = none`: nothing qualifies; the UI says so instead of drawing a grid
  of "no baseline" cells.

The UI shows a one-line notice, e.g.
`Outside daylight hours · showing last daylight cycle (27 Oct, 17:25)`.

A monitored string with no stored reading in the shown cycle is now drawn as
**No data** (outlined cell), not **No baseline** (hatched).

### Why 28 of 56 strings have no baseline on the box

Not a baseline bug. The box's mock replays only the reports in
`mock-fusionsolar/reports/`, and there is a single inverter report
(`Inverter_BN2531044120_MDB1 - Inverter-01_…xlsx`). `mdb1-inverter-02` and its
28 strings come from the seeded demo catalog (`app/cli/catalog.py`), are not
in the mock's device list, and therefore have **zero telemetry rows**
(`string_readings` has 28 distinct strings, all on inverter-01). With no
samples there are no cells. The builder report now separates this case:
`strings_without_samples` (API) / `no_samples=N` (CLI) next to
`insufficient=…`; on the box it reports `coverage=28/56 … no_samples=28`.
Baseline hours are 6–18 because the replayed day has irradiance only then.
Fix for a real deployment: add inverter-02's reports (or the northbound
source), or mark those strings unmonitored if they are not wired.

## Task 2: e2e green and repeatable

- **Deterministic state.** New test-mode route `POST /api/v1/operations/e2e-reset`
  (`app/services/operations/e2e_reset.py`, registered only when `APP_ENV=test`,
  requires `run_operations`). It truncates all application tables except
  `roles`/`users`/`user_roles`, deletes every user but `master`, truncates all
  telemetry tables, reruns the catalog seed and the demo scenario. It refuses
  unless both database names end in `_e2e` or `_test`. Playwright calls it once
  per run from `e2e/global-setup.ts`, so the operator spec always starts with
  an **open** alert and a **monitored** toggle string (previous runs left them
  acknowledged / unmonitored).
- **Offline "New task".** `/auth/me` is excluded from the query persister and
  the service-worker cache, so offline the permission check had no user and
  hid every role-gated button. The last `/auth/me` body is now kept in
  `sessionStorage` next to the token (`solaraim.current_user`), returned only
  while the token subject matches its `id`, dropped when the user changes and
  on logout, and used as `initialData` for the `['auth','me']` query. Online the
  server stays the authority.
- **Spec fixes.** The offline spec now checks the disabled submit with a
  dispatched click and an Enter (the forced click reported "outside of the
  viewport" during the drawer slide-in), then closes the drawer before opening
  the System menu (the open drawer's overlay blocked it until the 180 s timeout).
- Result on the box: `8 passed` twice in a row.

## Task 3: Users, Settings, Ingestion, Maintenance and the alert drawer

- **Users**: filterable dense table (inline role select, Active and Alert-email
  switches, password state) with a right-side drawer for "New user" and "Edit".
  Email stays read-only after creation because the update API has no email field.
- **Settings**: a category rail (Detection, Baseline, Ingestion, Notifications)
  with scroll-spy, one compact row per key; Save is highlighted only when dirty.
- **Ingestion**: KPI strip (source, last cycle, succeeded, rejected), one ops bar
  for "Run cycle" / "Rebuild baselines" (operations role only), and a dense cycle
  table with a Details drawer.
- **Maintenance**:
  - new nullable `maintenance_tasks.due_date` (DATE, migration `0006`), accepted
    by `POST /api/v1/maintenance` and returned on every task;
  - the "Asset id" field became a searchable picker over the selected plant, its
    inverters and every string ("Inverter · PV12 (code)"); panels and pasted ids
    use "Panel or other asset by id";
  - a Due column; open tasks past the due date (in the plant's zone) read
    "overdue".
- **Alerts**: clicking an alarm opens the detail in a right-side drawer. The URL
  is `/alerts?alert=<id>`, so it can be shared or reloaded; "Open full page"
  still goes to `/alerts/<id>`. Both use the same `AlertDetail` component.

## Task 4: 252-string plant at 1366×768

- Fixture: `frontend/e2e/fixtures/plant252.ts` serves a read-only demo plant of
  9 inverters × 28 strings through Playwright route mocks (deterministic
  deviations, a few low/high/zero/no-data cells and one unmonitored string). It is
  test/demo only and never written to a database.
- Spec: `frontend/e2e/heatmap-252.spec.ts` (light and dark) asserts that all 252
  cells sit inside the 1366×768 viewport, that nothing between the matrix and the
  page scrolls, that the 9 row labels are at least 11 px and not truncated, and
  that the 28 column numbers are at least 10 px and not clipped.
- Layout change: the existing grid already fitted; the only fix was the column
  header, which showed every other number. It now numbers every column when
  there are 32 or fewer (every other above that).

## Task 5: daily PR, energy lost per low string, LKR

Where: Overview → "Performance, last 7 days" card, and the new **Reports** page
(`/reports?week=YYYY-MM-DD`, primary nav) with a week picker, a daily table, a
per-string table and **Download CSV** / **Download PDF**.

API (view permission, plant-local days `[from, to)`, at most 31):

- `GET /api/v1/plants/{id}/performance?from=&to=` → JSON per day.
- `GET /api/v1/plants/{id}/performance/report.csv` → one `plant` row per day and
  one `string` row per string that lost energy that day.
- `GET /api/v1/plants/{id}/performance/report.pdf` → a plain A4 summary. It is
  written by a ~60-line PDF writer in `app/services/reports/export.py` (Courier
  text, Flate streams), so no new dependency was added.

Settings → **Economics** (new category, stored in `system_configuration`, both
unset by default, empty field = unset):

- `tariff_lkr_per_kwh`: positive number, LKR per kWh.
- `dc_capacity_kwp`: positive number, plant DC capacity. The data model has no
  capacity anywhere, so PR cannot be computed without it.

### Formulas (plant-local calendar day)

- **Insolation** H [kWh/m²] = trapezoidal integral of the plant irradiance
  sensor (W/m²) over the day ÷ 1000. Samples more than 30 min apart are not
  joined.
- **Performance ratio** PR = E_AC / (P_DC,STC × H / G_STC), with E_AC the day's
  yield in kWh (largest `daily_yield_kwh` of the day), P_DC,STC the configured
  DC capacity in kWp and G_STC = 1 kW/m². So PR = E / (kWp × H).
  Shown as "—" with the reason when the capacity is unset, there is no yield
  reading, or no irradiance.
- **Energy lost by a string** [kWh] = Σ over its readings with actual ÷ expected
  current below `low_current_ratio` (0.60 by default) and irradiance at least
  `eval_min_irradiance_w_m2` of (I_expected − I_actual) × V × Δt / 1000. A zero
  current reading counts too (ratio 0). I_expected is the effective baseline
  for the string, hour, month and irradiance bucket (same lookup as detection).
  V is the string's own voltage, or, when missing/zero (an open string), the
  median voltage of the plant's other strings at that timestamp. Δt is the time
  to the string's next reading, capped at 15 min.
- **LKR** = kWh lost × tariff. "—" plus "set tariff in Settings" while unset.
- **Expected kWh** in the table is the same sum using I_expected for every
  judged reading; it shows how much of the plant the loss figure covers.
- When no reading of the day had a baseline value the day reads "Expected value
  cannot be computed (no baseline)" and lost kWh is "—", not 0.
- Week PR on the Reports page is energy-weighted: Σ E / Σ (kWp × H) over the
  days where PR was computed.

Notes:
- Dev data from the mock repeats the same day, so every dev day has identical
  figures. The inverter-02 strings have no telemetry (see the 28-string note
  above), so they never contribute.
- The capacity is one value per installation, not per plant. Fine for the single
  plant today; per-plant capacity would need a column on `plants`.
- The PDF is deliberately plain (monospace table). Per-string rows beyond 40 are
  in the CSV.

Tests: `backend/tests/unit/test_performance_math.py` (insolation, PR, value
validation, PDF structure), `backend/tests/integration/test_performance_routes.py`
(end-to-end numbers with a real baseline cell, unset values, no-baseline day,
range bounds, CSV and PDF), `frontend/src/features/reports/*.test.ts(x)` and
two new Settings tests.

## Task 6: smarter alerts (grouping, shelving, hourly digest)

### Grouping
`GET /api/v1/plants/{id}/alert-groups` (permission `view`; `status`, `severity`,
`limit`, `offset`) groups alerts by string and alarm type (`string_id` +
`fingerprint`). Each group carries `count`, `active_count`, the highest
severity, the earliest `first_detected_at`, the latest `last_seen_at` and the
newest alert. On `/alerts` the "View" control switches between "List" and
"Grouped by string + type" (`?view=grouped`). Clicking a group opens its newest
alert in the drawer.

### Shelve for 2 h
- `POST /alerts/{id}/shelve` and `/unshelve` need `acknowledge_alerts`, the
  same permission as acknowledge. Viewers don't see the button.
- Only open or acknowledged alerts can be shelved. Shelving a resolved alert
  returns 409. Shelving again restarts the 2 h.
- Every shelve, manual unshelve and expiry is audited (`alert.shelve` and
  `alert.unshelve` with `reason` manual/expired). Expiry rows have no user.
- "Shelved" is computed against the current time, so a shelf lapses on its
  own. The `alert-shelf-expiry` job runs every minute; it clears the columns
  and writes the audit row. Resolving an alert clears its shelf.
- The list hides shelved alerts by default (`shelved=false`). "Show shelved"
  brings them back with "Shelved until …" under the status. The drawer has
  "Shelve for 2 h" or "Unshelve" plus a "Shelved until" row.
- Migration `0007` adds `alerts.shelved_until`, `shelved_by` and `shelved_at`.

### Hourly email digest
- New notification setting `delivery_mode`: `immediate` (default, unchanged
  behaviour) or `hourly_digest`.
- In digest mode, a confirmed alert sends no immediate mail. The
  `notification-digest` job runs at minute 1 of every UTC hour and sends one
  email per recipient. The email lists the alerts confirmed in the previous
  whole hour, grouped by inverter/string/type with "×N", and leaves out shelved
  alerts and alerts below `min_severity`.
- Digests reuse `notification_history`: a `kind` column (`alert`/`digest`),
  `window_start`/`window_end`, and a nullable `alert_id`. A partial unique
  index on (recipient, window_start) for digests makes the job idempotent.
- Failed digests go through the same retry path: they are re-rendered on retry,
  and a row fails if every alert in the window is gone.
- Endpoints: `GET /operations/digests` (view) and `POST
  /operations/send-digest` (run_operations, sends the previous hour now).

Notes and what is left:
- The dev mock only produced one confirmation per string, so the grouped
  screenshot shows groups of 1. Grouping by count >1 is covered by
  `test_alert_ops.py`.
- There is no UI page for digest history yet. The API exists.
- Shelving is per alert, not per group.

Tests:
- `backend/tests/integration/test_alert_ops.py` (11 tests: groups, role
  gating, audit, expiry, digest grouping, idempotency, retry, routes)
- digest template and delivery mode parsing in `test_notification_templates.py`
- `frontend/src/features/alerts/shelf.test.ts`
- 4 new alerts screen tests and a Settings PUT test

## Task 7: code splitting

- `src/app/router.tsx` loads every page with `React.lazy`. Each route sits in a
  `Suspense` with a "Loading page" skeleton inside the app shell, so the header
  and navigation stay on screen while a page chunk loads.
- recharts is out of the Overview page chunk. The Sparkline, yield bars and
  power area charts are in `features/overview/OverviewCharts.tsx`, which loads
  lazily with a chart skeleton as the fallback. The String detail chart
  (`StringChart.tsx`) is already in its route chunk. The heatmap is in the
  `HeatmapPage` route chunk.
- Build, before and after:

| | Before (936c98f) | After |
|---|---|---|
| Main chunk `index-*.js` | 1,146.66 kB (gzip 338.06 kB), with the >500 kB warning | 403.14 kB (gzip 127.54 kB), no warning |
| recharts | in the main chunk | `CartesianChart-*.js` 354.57 kB, shared by Overview charts and String detail |
| Largest page chunks | — | StringDetailPage 34.5 kB, OverviewCharts 36.7 kB, OverviewPage 21.7 kB, HeatmapPage 13.8 kB |
| PWA precache | 13 entries (1,443 KiB) | 62 entries (1,470 KiB) |

- The PWA still precaches everything: `globPatterns` already matched
  `**/*.js`, so every lazy chunk is in the precache manifest. Offline
  navigation to a page not opened before still works.
- The offline e2e (`e2e/offline.spec.ts`, both tests) passes. See the Task 8
  run.
- e2e fix found on the way: the Task 5 "set tariff in Settings" hint made
  `getByRole('link', { name: 'Settings' })` match two links. Navigation
  link lookups in the e2e specs now use `exact: true`.
- The chunk size warning limit is unchanged (Vite default, 500 kB).

## Task 8: README and release

- README has new "Features" and "Screenshots" sections. Its screenshots are
  in `docs/screenshots/`, copied from this run's 1366×768 shots.
- `fix/ui-bugs` was already in `main` (0 commits ahead). `main` is an ancestor
  of `feat/ops-polish`, so the merge is a fast-forward.
- `main` is pushed only after backend pytest, mock tests, vitest, lint, tsc,
  build and the full Playwright e2e suite all pass on the final commit.
- No tag was created or pushed.
