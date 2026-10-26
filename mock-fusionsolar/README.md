# mock-fusionsolar

A separate FastAPI process that replays downloaded FusionSolar xlsx reports against a simulated clock and serves the project-defined contract in `plans/02-data-source-contract.md` section 4. It is SolarAIM's interim data source. It does not imitate Huawei's API, has no authentication, and imports nothing from `backend/`.

The mock remains the fallback adapter. The backend selects it with `SOURCE_ADAPTER=mock`. Switching to Northbound leaves this process installed. Rollback is that same setting. The steps are in [docs/user-guide/switch-to-northbound.md](../docs/user-guide/switch-to-northbound.md).

## Setup and run

Python 3.12 and [uv](https://docs.astral.sh/uv/) are required. From `mock-fusionsolar/`:

```text
uv sync
uv run uvicorn mock_fusionsolar.main:app --host 127.0.0.1 --port 8001
```

The control page is at `http://127.0.0.1:8001/ui/`. Copy `.env.example` to `.env` to change settings.

With Docker, from the repository root:

```text
docker compose -f infra/docker-compose.yml up -d mock-fusionsolar
```

The service builds from this folder, mounts `reports/` read-only at `/app/reports`, and listens on `MOCK_PORT` (default 8001). `MOCK_CLOCK_SPEED` and `MOCK_REPLAY_START` in `infra/.env` set `DEFAULT_CLOCK_SPEED` and `REPLAY_START`.

## Environment

| Variable | Role |
|---|---|
| `REPORTS_DIR` | Folder searched recursively for `*.xlsx`. Default `reports`. A missing or empty folder loads zero files. |
| `PLANT_TIMEZONE` | IANA name used to read `Start Time`. Default `Asia/Colombo`. |
| `DEFAULT_CLOCK_SPEED` | `1`, `12`, `60`, or `0` (paused). Default `1`. |
| `REPLAY_START` | ISO-8601 start of the simulated clock. Unset means 00:00 on the first covered local day. |
| `UNMONITORED_HINT_MAX_CURRENT_A` | Provisional. A string whose daylight peak current stays below this is listed with `monitored_hint=false`. Default `1.0`. |

## Endpoints

All under `/api/v1`. Timestamps are ISO-8601 with the plant offset, for example `2026-09-28T13:05:00+05:30`.

| Method | Path | Notes |
|---|---|---|
| GET | `/health` | Loaded files, row counts per report type, covered local dates. |
| GET | `/plants` | `id`, `name`, `timezone`. |
| GET | `/plants/{plant_id}/devices` | Loggers, inverters, strings, and EMI with `id`, `code`, `type`, `name`, `parent_id`, `monitored_hint`. `monitored_hint` is a boolean on strings and null on every other type. |
| GET | `/plants/{plant_id}/readings?from=&to=` | Half-open window `[from, to)`. Both bounds need an offset. `to` is clipped to simulated now, so a row stamped exactly at now is served by the next request. Pages hold at most 5,000 rows; follow `next` until it is null. |
| GET | `/time` | Simulated `now`, `speed`, `paused`, `replay_start`, and `replay_end` (end of the last covered day). `replay_start` does not move when the speed changes or the clock jumps. |
| POST | `/control/clock` | `{"speed": 0 \| 1 \| 12 \| 60, "jump_to": "..."}`. Speed changes keep simulated time continuous. |
| POST | `/control/faults` | `{"string_id", "kind": "multiplier" \| "disconnect", "factor", "from", "until"}`. |
| GET | `/control/faults` | Active faults and cloud events. Added for the control page; not part of the data contract. |
| DELETE | `/control/faults/{fault_id}` | 204, or 404 if unknown. |
| POST | `/control/cloud` | `{"string_ids": [...], "factor", "from", "until"}`. |
| POST | `/control/reload` | Re-reads `REPORTS_DIR`. The clock and the fault store are kept. |

JSON schemas for every response body are in `contract/`. `tests/test_contract.py` validates each endpoint against them, and the backend mock adapter uses the same files.

## Faults and cloud events

Both are applied when readings are served; the loaded series is never edited. A fault or cloud event covers `from <= observed_at < until`. `multiplier` and cloud events multiply string current by `factor`, and overlapping effects multiply together. `disconnect` sets current to 0.0. Voltage is never changed.

## Adding report days

1. Download the Inverter, EMI, and SmartLogger reports for the day from FusionSolar.
2. Put them anywhere under `reports/`. Sub-folders and file names do not matter: the report type is read from the row 4 headers, and the file name is used only for the device serial that becomes the inverter or EMI `id`.
3. Call `POST /api/v1/control/reload` or press **Reload reports** on the control page.

Missing required headers fail the file with a clear error. Unknown headers are logged and ignored.

## How the loop works

Each device keeps its own series. A local date that a device's reports cover is served as recorded with `replayed: false`. Any other date, in the future or before `replay_start`, is served from covered day number `(date - first covered date) mod (number of covered days)`, shifted to the requested date at the same local wall-clock time, with `replayed: true`. With one covered day, every other day is a copy of that day. A 28-day backfill against one real day returns 28 shifted copies.

## Known limitations

- Only the days in `reports/` are real. Everything else is a shifted copy, so baselines built from backfill repeat the same days. More downloaded days give better baselines.
- A gap between covered days is also filled from the loop, not left empty.
- The clock, faults, and cloud events are in memory and are lost on restart.
- `monitored_hint` comes from a provisional current threshold, not from plant configuration.
- The sample `reports/` holds one day (2026-09-28) for one inverter.

## Handoff to Phase 3

- Base URL: `http://127.0.0.1:8001/api/v1` locally, `http://mock-fusionsolar:8001/api/v1` inside compose. Schemas: `mock-fusionsolar/contract/`.
- Map devices by `(source_key="mock", source_asset_id=id)`. Codes follow `plans/02-data-source-contract.md` section 5.
- Create strings with `monitored_hint=false` as `monitored=false` on first sync.
