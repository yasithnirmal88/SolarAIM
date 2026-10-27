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
