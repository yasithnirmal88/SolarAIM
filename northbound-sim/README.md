# northbound-sim: FusionSolar Northbound API simulator

A small FastAPI service that answers the Huawei FusionSolar (SmartPVMS) Northbound
**API-account** calls that SolarAIM's real adapter (`backend/app/sources/northbound/`,
`SOURCE_ADAPTER=northbound`) makes, with data from the same FusionSolar 5-minute xlsx
exports the report-replay mock reads. It exists to demonstrate and test the real-API
path end to end before a real Northbound account is available. It is not a Huawei
service and its credentials are fake.

The behaviour follows the SmartPVMS NBI reference as recorded in
[ADR-0008](../docs/adr/ADR-0008-northbound-adapter.md). The backend adapter was not
changed to fit the simulator.

## Endpoints

All `POST`, JSON body, HTTP 200 with `{success, failCode, params: {..., currentTime}, message, data}`.

| Path | What it serves |
|---|---|
| `/thirdData/login` | `userName` + `systemCode`. Token in the `XSRF-TOKEN` response header (and cookie). Wrong account: `failCode` 20400; five wrong in 10 min lock it for 30 min. |
| `/thirdData/logout` | `xsrfToken`. Expires the token. |
| `/thirdData/stations` | Plant list, `pageNo`, 100 per page. `plantName` is the reports' Site Name; `plantCode` is synthetic (`NB_SIM_PLANT_CODE`, default `NE=33000001`). |
| `/thirdData/getDevList` | `stationCodes`. One row per report device: SmartLogger `devTypeId` 2, string inverters 1, EMI 10. `id` is the Device ID in the export file name, `esnCode` the SN, `devName` the device name. |
| `/thirdData/getDevRealKpi` | `devIds` or `sns` + `devTypeId` (≤100). Latest row at or before the clock. Inverter keys `pv1_u`..`pv36_i`, `active_power`, `inverter_state`, `day_cap`, `temperature` (+ documented keys the reports lack, as null); EMI `radiant_line`, `temperature`, `pv_temperature`, `wind_speed`, `wind_direction`. No `collectTime`. |
| `/thirdData/getDevHistoryKpi` | `devIds` or `sns` + `devTypeId` (≤10, `failCode` 30031) + `startTime`/`endTime` ms (≤3 days, 30032; start ≥ end, 20604). 5-minute rows with `collectTime`, both ends inclusive, never after the clock. |
| `/thirdData/getStationRealKpi` | `stationCodes`. `day_power`, `total_power` (kWh) from the SmartLogger at the clock, `month_power`, `real_health_state`. |

A data call without the current token answers `failCode` 305. A new login invalidates the
previous token (one online session per account). Tokens last 30 minutes and every call
extends them. Report status text is mapped to the documented `inverter_state` codes
(`Grid connected` → 512, `Standby : no sunlight` → 40960, ...). Missing/invalid parameters
use the documented codes (20005, 20006, 20008, 20010, 20012, 20013, 20605, ...).

Not simulated: OAuth Connect, control/configuration APIs, hourly/daily/monthly reports,
alarms, SN-only devices without a report, and the SmartLogger that hosts the EMI
(`MDB 2`), which has no export.

## Simulator controls (not part of the Huawei API)

| Path | |
|---|---|
| `GET /health` | Container health. |
| `GET /sim/status` | Clock, loaded data range, devices, logins, call-limit usage, pending faults. |
| `POST /sim/clock` | `{"at": "2025-12-19T12:00:00+05:30", "speed": 1}`; either field optional. |
| `POST /sim/faults` | `{"failCode": 407, "count": 2, "path": "/thirdData/getDevHistoryKpi"}` (path `*` = any data call). 305 also expires the token. `DELETE /sim/faults` clears. |
| `POST /sim/expire-token` | Expire the current token now. |
| `GET /sim/calls?last=100` | Counts per path and failCode, and the most recent calls (no tokens). |

`NB_SIM_CONTROL_ENABLED=false` removes `/sim/*`.

## Settings (`NB_SIM_*`)

| Variable | Default | |
|---|---|---|
| `REPORTS_DIR` | `reports` (`/app/reports` in the image) | xlsx exports, any sub-folders. Date-split exports of one device merge. |
| `PLANT_TIMEZONE` | `Asia/Colombo` | |
| `USER_NAME`, `SYSTEM_CODE` | `solaraim-nb-demo`, `demo-system-code` | Fake account. |
| `PLANT_CODE`, `PLANT_CAPACITY_KWP`, `PLANT_ADDRESS` | `NE=33000001`, unset, unset | |
| `CLOCK_START` | 12:00 plant-local on the last day with data | ISO-8601. |
| `CLOCK_SPEED` | `1` | Simulated seconds per real second; 0 pauses. |
| `ENFORCE_LIMITS` | `false` | `true`: section 4.2 budgets (login 5/10 min, plant list 34/day, device list 25/day, real-time plant 1/5 min, real-time device Σroundup(n/100)/5 min, history Σroundup(n/10)+24/day) answer `failCode` 407. |
| `DATA_DELAY_SECONDS` | `0` | Withhold rows newer than now − delay (FAQ 8.4: data usually arrives within 5 minutes). |
| `TOKEN_TTL_SECONDS` | `1800` | |

## Run

With Compose (from the repo root; see the root README, "Demo: real-API path with the fake
northbound server"):

```powershell
docker compose --profile northbound -f docker-compose.yml -f docker-compose.northbound.yml up --build -d --wait
```

Without Docker:

```bash
cd northbound-sim && uv sync
NB_SIM_REPORTS_DIR=../mock-fusionsolar/reports uv run uvicorn northbound_sim.main:app_factory --factory --port 8012
uv run pytest -q
```

## Scripts

- `scripts/adapter_check.py`: drives the backend's own `NorthboundClient` against a
  Northbound origin (health, assets, one day of history, one cycle window; with
  `CHECK_FAULTS=1` also 305 and 407 through `/sim/faults`). No database.
  `Get-Content -Raw northbound-sim/scripts/adapter_check.py | docker compose ... exec -T -e CHECK_FAULTS=1 backend python -`
- `scripts/confirm_mappings.py`: confirms every proposed northbound asset mapping through
  `POST /api/v1/operations/asset-mappings`, as the Asset mappings screen does.
- `scripts/shots.mjs`: dashboard screenshots with the Playwright that `frontend/` installs.
- `python -m northbound_sim.trim SRC DST --from 2025-12-01 --to 2026-01-01`: streamed
  copy of exports cut to a date range (also inside the image:
  `docker run --rm -v "<src>:/src:ro" -v "<dst>:/dst" solaraim-nb-northbound-sim /app/.venv/bin/python -m northbound_sim.trim /src /dst --from ... --to ...`).

The loader in `northbound_sim/loader/` is a verbatim copy of the mock's
(`tests/test_units.py` fails if they drift).
