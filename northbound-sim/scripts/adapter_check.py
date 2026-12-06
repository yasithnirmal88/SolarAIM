"""Drive SolarAIM's real NorthboundClient against a Northbound endpoint. Read-only.

No database is touched. Run inside the backend environment, for example:

    cd backend && uv run python ../northbound-sim/scripts/adapter_check.py
    docker compose exec -T backend python - < northbound-sim/scripts/adapter_check.py

Reads NORTHBOUND_BASE_URL, NORTHBOUND_USER_NAME, NORTHBOUND_SYSTEM_CODE from the
environment. Optional: CHECK_DAY=YYYY-MM-DD (plant-local day for history;
default the source day), CHECK_FAULTS=1 to also inject 305/407 through the
simulator's /sim/faults (simulator only, never a real host), CHECK_BUDGET=1 to
count the history calls one process may make per day before its limiter waits.
Prints counts only, never the token or the credentials.
"""

import json
import os
import sys
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, os.getcwd())  # run from backend/ (or /app in the image)

from pydantic import SecretStr  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.sources.base import SourceUnavailableError  # noqa: E402
from app.sources.northbound import NorthboundClient  # noqa: E402

ZONE = ZoneInfo(os.environ.get("PLANT_TIMEZONE", "Asia/Colombo"))
base = os.environ["NORTHBOUND_BASE_URL"].rstrip("/")
settings = Settings(
    application_database_url="postgresql://unused@localhost/unused",
    telemetry_database_url="postgresql://unused@localhost/unused",
    jwt_secret=SecretStr("adapter-check-not-used"),
    source_adapter="northbound",
    northbound_base_url=base,
    northbound_user_name=SecretStr(os.environ["NORTHBOUND_USER_NAME"]),
    northbound_system_code=SecretStr(os.environ["NORTHBOUND_SYSTEM_CODE"]),
)


def step(title: str) -> float:
    print(f"\n== {title}", flush=True)
    return time.perf_counter()


def done(started: float) -> None:
    print(f"   ({time.perf_counter() - started:.2f}s)")


def sim(path: str, body: dict | None = None, method: str = "POST") -> dict:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f"{base}{path}", data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


client = NorthboundClient(settings)
t = step("health() -> POST /thirdData/login + /thirdData/stations")
health = client.health()
source_time = health.source_time
print(f"   ok={health.ok} source_time={source_time.astimezone(ZONE).isoformat()}")
done(t)

t = step("fetch_assets() -> stations, getDevList, getDevRealKpi")
assets = client.fetch_assets()
kinds: dict[str, int] = {}
for asset in assets:
    kinds[asset.kind] = kinds.get(asset.kind, 0) + 1
print(f"   assets={len(assets)} by kind={kinds}")
for asset in assets:
    if asset.kind != "string":
        print(f"   {asset.kind:8} id={asset.source_asset_id} code={asset.code} name={asset.name!r} parent={asset.parent_source_asset_id}")
strings = [a for a in assets if a.kind == "string"]
if strings:
    print(f"   strings e.g. {strings[0].source_asset_id} .. {strings[-1].source_asset_id}")
done(t)

day_text = os.environ.get("CHECK_DAY")
day = datetime.strptime(day_text, "%Y-%m-%d").date() if day_text else source_time.astimezone(ZONE).date()
start = datetime(day.year, day.month, day.day, tzinfo=ZONE)
end = min(start + timedelta(days=1), source_time)
t = step(f"fetch_history({start.isoformat()} .. {end.astimezone(ZONE).isoformat()}) -> getDevHistoryKpi")
batches = list(client.fetch_history(start.astimezone(UTC), end.astimezone(UTC)))
s = sum(len(b.strings) for b in batches)
i = sum(len(b.inverters) for b in batches)
e = sum(len(b.environment) for b in batches)
print(f"   batches={len(batches)} strings={s} inverters={i} environment={e}")
if batches and batches[0].inverters:
    first = batches[0].inverters[0]
    print(f"   first inverter row: {first.source_asset_id} {first.observed_at.astimezone(ZONE).isoformat()} "
          f"P={first.active_power_kw}kW status={first.status_text!r} day={first.daily_energy_kwh}kWh T={first.internal_temp_c}C")
if batches and batches[0].environment:
    env = max(batches[0].environment, key=lambda r: r.irradiance_w_m2 or 0)
    print(f"   peak irradiance row: {env.observed_at.astimezone(ZONE).isoformat()} {env.irradiance_w_m2} W/m2 "
          f"ambient={env.ambient_temp_c}C module={env.module_temp_c}C wind={env.wind_speed_ms}m/s")
done(t)

window_end = source_time.replace(second=0, microsecond=0)
window_end -= timedelta(minutes=window_end.minute % 10)
window_start = window_end - timedelta(minutes=10)
t = step(f"fetch_readings({window_start.astimezone(ZONE).isoformat()} +10min) -> getDevHistoryKpi + getStationRealKpi")
batch = client.fetch_readings(window_start, window_end)
print(f"   strings={len(batch.strings)} inverters={len(batch.inverters)} environment={len(batch.environment)} plant={len(batch.plant)}")
for row in batch.plant:
    print(f"   plant snapshot {row.observed_at.astimezone(ZONE).isoformat()} day={row.daily_yield_kwh}kWh total={row.total_yield_kwh}kWh")
done(t)

if os.environ.get("CHECK_FAULTS") == "1":
    # Faults go on getDevHistoryKpi. getStationRealKpi is budgeted at one call
    # per 5 minutes, so the adapter's own limiter would (correctly) wait there.
    hour_end = window_end
    hour_start = hour_end - timedelta(hours=1)

    def history_rows() -> int:
        return sum(len(b.inverters) for b in client.fetch_history(hour_start, hour_end))

    t = step("token expiry: /sim/faults failCode 305 once on getDevHistoryKpi")
    sim("/sim/faults", {"failCode": 305, "count": 1, "path": "/thirdData/getDevHistoryKpi"})
    before = sim("/sim/status", method="GET")["session"]["logins"]
    rows = history_rows()
    after = sim("/sim/status", method="GET")["session"]["logins"]
    print(f"   recovered: inverter rows={rows} logins {before} -> {after} (one re-login, one retry)")
    done(t)

    t = step("rate limit: /sim/faults failCode 407 twice on getDevHistoryKpi")
    sim("/sim/faults", {"failCode": 407, "count": 2, "path": "/thirdData/getDevHistoryKpi"})
    print(f"   recovered after backoff (0.5s + 1s): inverter rows={history_rows()}")
    done(t)

    t = step("rate limit that does not clear: failCode 407 x3")
    sim("/sim/faults", {"failCode": 407, "count": 3, "path": "/thirdData/getDevHistoryKpi"})
    try:
        history_rows()
        print("   unexpected: no error")
    except SourceUnavailableError as exc:
        print(f"   SourceUnavailableError: {exc}  (retryable; a cycle would be marked failed, nothing stored)")
    done(t)

if os.environ.get("CHECK_BUDGET") == "1":
    # How many Historical Device Data calls the adapter's own limiter lets one
    # process make before it wants to sleep. A scheduled cycle makes one call per
    # device type with KPI data (inverters, EMI), so 2 per cycle.
    class WouldSleep(Exception):
        pass

    def no_long_sleep(seconds: float) -> None:
        if seconds > 5:
            raise WouldSleep(seconds)
        time.sleep(seconds)

    t = step("history call budget of one process (fresh NorthboundClient)")
    budget_client = NorthboundClient(settings, sleep=no_long_sleep)
    budget_client.fetch_assets()  # device list -> per-type device counts
    calls_made = 0
    slot_end = window_end
    try:
        while calls_made < 200:
            slot_start = slot_end - timedelta(minutes=10)
            batches = list(budget_client.fetch_history(slot_start, slot_end))
            calls_made += 2 * len(batches)
            slot_end = slot_start
    except WouldSleep as exc:
        print(f"   limiter allowed {calls_made} getDevHistoryKpi calls in whole cycles (the next one hit the budget), then asked to sleep {float(str(exc)):.0f}s (~{float(str(exc)) / 3600:.1f} h)")
        print(f"   = {calls_made // 2} ten-minute cycles per 24 h; the scheduler needs 144")
    budget_client.close()
    done(t)

if os.environ.get("CHECK_FAULTS") == "1" or os.environ.get("CHECK_BUDGET") == "1":
    calls = sim("/sim/calls?last=1", method="GET")["counts"]
    print("\n== simulator call counts by path and failCode")
    for path, codes in sorted(calls.items()):
        print(f"   {path}: {codes}")
client.close()
