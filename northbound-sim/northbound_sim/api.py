"""FusionSolar Northbound (SmartPVMS NBI) API-account endpoints, served from reports.

Only the Basic APIs the SolarAIM adapter calls are implemented, all as
``POST /thirdData/...`` with JSON bodies (ADR-0008, "Calls the adapter makes").
Every response is HTTP 200 with ``success``/``failCode``/``params``/``message``/
``data``. ``params.currentTime`` is the simulated clock in epoch milliseconds.
"""

import json
import logging
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from northbound_sim.clock import SimClock
from northbound_sim.model import (
    EMI,
    SMART_LOGGER,
    STRING_INVERTER,
    Device,
    PlantModel,
    SimModel,
    emi_data_item_map,
    inverter_data_item_map,
)
from northbound_sim.session import (
    DEV_HISTORY,
    DEV_LIST,
    DEV_REAL,
    LOGIN,
    LOGOUT,
    STATION_REAL,
    STATIONS,
    CallLimits,
    CallLog,
    Fault,
    FaultStore,
    SessionStore,
)

logger = logging.getLogger("northbound_sim")

TOKEN_HEADER = "XSRF-TOKEN"
_THREE_DAYS_MS = 3 * 86_400_000
_PAGE_SIZE = 100
# Device types the KPI APIs accept (ADR-0008 / NBI 5.1.2). SmartLogger (2) is not one.
_KPI_TYPES = frozenset({1, 10, 17, 38, 39, 41, 47})
_LOGIN_MESSAGE = "Northbound API simulator (SolarAIM demo). Not a Huawei service."


class NbError(Exception):
    def __init__(self, fail_code: int, message: str | None = None) -> None:
        super().__init__(message or str(fail_code))
        self.fail_code = fail_code
        self.message = message


class SimState:
    def __init__(
        self,
        model: SimModel,
        clock: SimClock,
        sessions: SessionStore,
        *,
        timezone: str,
        enforce_limits: bool,
        data_delay_seconds: float,
        monotonic: Callable[[], float] | None = None,
    ) -> None:
        self.model = model
        self.clock = clock
        self.sessions = sessions
        self.zone = ZoneInfo(timezone)
        self.enforce_limits = enforce_limits
        self.data_delay_ms = int(data_delay_seconds * 1000)
        counts: dict[int, int] = {}
        for device in model.devices:
            counts[device.dev_type_id] = counts.get(device.dev_type_id, 0) + 1
        self.limits = CallLimits(max(len(model.plants), 1), counts, monotonic)
        self.faults = FaultStore()
        self.calls = CallLog()

    def visible_ms(self) -> int:
        return self.clock.now_ms() - self.data_delay_ms


def _envelope(
    state: SimState,
    params: dict[str, Any],
    *,
    data: Any = None,
    fail_code: int = 0,
    message: str | None = None,
) -> dict[str, Any]:
    echoed = {k: v for k, v in params.items() if k not in {"systemCode", "xsrfToken"}}
    echoed["currentTime"] = state.clock.now_ms()
    return {
        "success": fail_code == 0,
        "failCode": fail_code,
        "params": echoed,
        "message": message,
        "data": data,
    }


def _token(request: Request) -> str | None:
    header = request.headers.get(TOKEN_HEADER)
    if header and header.strip():
        return header.strip()
    cookie = request.cookies.get(TOKEN_HEADER)
    return cookie.strip() if cookie else None


def _ids(text: object, code_if_empty: int = 20005) -> list[str]:
    if text is None:
        raise NbError(code_if_empty)
    values = [part.strip() for part in str(text).split(",") if part.strip()]
    if not values:
        raise NbError(code_if_empty)
    return values


def _int(value: object, code_if_missing: int) -> int:
    if value is None or value == "":
        raise NbError(code_if_missing)
    if isinstance(value, bool):
        raise NbError(20611)
    try:
        return int(str(value).strip())
    except ValueError:
        raise NbError(20611) from None


def _devices_for(
    state: SimState, body: dict[str, Any], max_devices: int, too_many: int
) -> tuple[int, list[Device]]:
    dev_type_id = _int(body.get("devTypeId"), 20008)
    if dev_type_id not in _KPI_TYPES:
        raise NbError(20013)
    if body.get("devIds") not in (None, ""):
        keys = _ids(body.get("devIds"))
        found = [state.model.device(int(k)) if k.isdigit() else None for k in keys]
    elif body.get("sns") not in (None, ""):
        keys = _ids(body.get("sns"))
        found = [state.model.device_by_sn(k) for k in keys]
    else:
        raise NbError(20005)
    if len(keys) > max_devices:
        raise NbError(too_many)
    devices: list[Device] = []
    for device in found:
        if device is None or device.dev_type_id != dev_type_id:
            raise NbError(20006)
        devices.append(device)
    return dev_type_id, devices


def _plants_for(state: SimState, body: dict[str, Any]) -> list[PlantModel]:
    codes = _ids(body.get("stationCodes"), 20010)
    if len(codes) > 100:
        raise NbError(20015)
    plants = [p for code in codes if (p := state.model.plant(code)) is not None]
    if not plants:
        raise NbError(20007)
    return plants


def _data_item_map(device: Device, values: dict[str, Any], *, realtime: bool) -> dict[str, Any]:
    if device.dev_type_id == STRING_INVERTER:
        return inverter_data_item_map(values, realtime=realtime)
    if device.dev_type_id == EMI:
        return emi_data_item_map(values)
    return dict(values)


def _empty_map(device: Device) -> dict[str, Any]:
    return _data_item_map(device, dict.fromkeys(device.series.keys), realtime=False)


# --- handlers -------------------------------------------------------------


def _stations(state: SimState, body: dict[str, Any]) -> Any:
    page_no = _int(body.get("pageNo"), 20612)
    if page_no < 1:
        raise NbError(20611)
    rows = [plant.as_plant_row() for plant in state.model.plants]
    total = len(rows)
    page_count = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
    start = (page_no - 1) * _PAGE_SIZE
    return {
        "list": rows[start : start + _PAGE_SIZE],
        "pageCount": page_count,
        "pageNo": page_no,
        "pageSize": _PAGE_SIZE,
        "total": total,
    }


def _dev_list(state: SimState, body: dict[str, Any]) -> Any:
    return [device.as_device_row() for plant in _plants_for(state, body) for device in plant.devices]


def _station_real(state: SimState, body: dict[str, Any]) -> Any:
    visible = state.visible_ms()
    out = []
    for plant in _plants_for(state, body):
        logger_device = plant.logger()
        item: dict[str, Any] = {
            "day_power": None,
            "month_power": None,
            "total_power": None,
            "day_income": None,
            "total_income": None,
            "real_health_state": 1,
        }
        if logger_device is not None:
            latest = logger_device.series.latest(visible)
            if latest is not None:
                at_ms, values = latest
                item["day_power"] = values.get("day_power")
                item["total_power"] = values.get("total_power")
                item["month_power"] = _month_power(state, logger_device, visible)
                item["real_health_state"] = 3 if visible - at_ms <= 30 * 60_000 else 1
        out.append({"stationCode": plant.code, "dataItemMap": item})
    return out


def _month_power(state: SimState, logger_device: Device, visible_ms: int) -> float | None:
    now_local = datetime.fromtimestamp(visible_ms / 1000, tz=state.zone)
    month_start = now_local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    per_day: dict[str, float] = {}
    for at_ms, values in logger_device.series.between(int(month_start.timestamp() * 1000), visible_ms):
        value = values.get("day_power")
        if isinstance(value, float):
            day = datetime.fromtimestamp(at_ms / 1000, tz=state.zone).date().isoformat()
            per_day[day] = max(per_day.get(day, 0.0), value)
    return round(sum(per_day.values()), 3) if per_day else None


def _dev_real(state: SimState, body: dict[str, Any]) -> Any:
    _, devices = _devices_for(state, body, 100, 20016)
    visible = state.visible_ms()
    out = []
    for device in devices:
        latest = device.series.latest(visible)
        item = _empty_map(device) if latest is None else _data_item_map(device, latest[1], realtime=True)
        out.append({"devId": device.id, "sn": device.esn_code, "dataItemMap": item})
    return out


def _dev_history(state: SimState, body: dict[str, Any]) -> Any:
    _, devices = _devices_for(state, body, 10, 30031)
    start = _int(body.get("startTime"), 20012)
    end = _int(body.get("endTime"), 20012)
    if start < 0 or end < 0:
        raise NbError(20605)
    if start >= end:
        raise NbError(20604)
    if end - start > _THREE_DAYS_MS:
        raise NbError(30032)
    end = min(end, state.visible_ms())
    out = []
    for device in devices:
        for at_ms, values in device.series.between(start, end):
            out.append(
                {
                    "devId": device.id,
                    "sn": device.esn_code,
                    "collectTime": at_ms,
                    "dataItemMap": _data_item_map(device, values, realtime=False),
                }
            )
    return out


_HANDLERS: dict[str, Callable[[SimState, dict[str, Any]], Any]] = {
    STATIONS: _stations,
    DEV_LIST: _dev_list,
    STATION_REAL: _station_real,
    DEV_REAL: _dev_real,
    DEV_HISTORY: _dev_history,
}


def _summary(path: str, body: dict[str, Any], data: Any) -> dict[str, Any]:
    info: dict[str, Any] = {}
    for key in ("pageNo", "stationCodes", "devTypeId", "startTime", "endTime"):
        if key in body:
            info[key] = body[key]
    for key in ("devIds", "sns"):
        if body.get(key):
            info["devices"] = len(str(body[key]).split(","))
    if isinstance(data, list):
        info["rows"] = len(data)
    elif isinstance(data, dict) and isinstance(data.get("list"), list):
        info["rows"] = len(data["list"])
    return info


def build_thirddata_router(state: SimState) -> APIRouter:
    router = APIRouter()

    async def _body(request: Request) -> dict[str, Any] | None:
        raw = await request.body()
        if not raw.strip():
            return {}
        try:
            parsed = json.loads(raw)
        except ValueError:
            return None
        return parsed if isinstance(parsed, dict) else None

    def _finish(path: str, body: dict[str, Any], payload: dict[str, Any], started: float, data: Any = None) -> None:
        entry = {
            "at": state.clock.now().isoformat(),
            "path": path,
            "failCode": payload["failCode"],
            "ms": round((time.perf_counter() - started) * 1000, 1),
            **_summary(path, body, data),
        }
        state.calls.record(entry)
        logger.info(
            "thirdData %s failCode=%s %s",
            path,
            payload["failCode"],
            " ".join(f"{k}={v}" for k, v in entry.items() if k not in {"path", "failCode", "at"}),
        )

    def _bad_request() -> JSONResponse:
        return JSONResponse(status_code=400, content={"message": "Parameter verification failed"})

    @router.post(LOGIN)
    async def login(request: Request) -> JSONResponse:
        started = time.perf_counter()
        body = await _body(request)
        if body is None:
            return _bad_request()
        fault = state.faults.take(LOGIN)
        if fault is not None:
            payload = _envelope(state, body, fail_code=fault)
        elif state.enforce_limits and not state.limits.take(LOGIN):
            payload = _envelope(state, body, fail_code=407)
        else:
            token = state.sessions.login(body.get("userName"), body.get("systemCode"))
            if token is None:
                payload = _envelope(state, body, fail_code=20400)
            else:
                payload = _envelope(state, body, message=_LOGIN_MESSAGE)
                _finish(LOGIN, {}, payload, started)
                response = JSONResponse(payload)
                response.headers[TOKEN_HEADER] = token
                response.set_cookie(TOKEN_HEADER, token, httponly=True, samesite="strict")
                return response
        _finish(LOGIN, {}, payload, started)
        return JSONResponse(payload)

    @router.post(LOGOUT)
    async def logout(request: Request) -> JSONResponse:
        started = time.perf_counter()
        body = await _body(request)
        if body is None:
            return _bad_request()
        if state.enforce_limits and not state.limits.take(LOGOUT):
            payload = _envelope(state, body, fail_code=407)
        else:
            token = body.get("xsrfToken") or _token(request)
            ok = state.sessions.logout(token if isinstance(token, str) else None)
            payload = _envelope(state, body, fail_code=0 if ok else 305)
        _finish(LOGOUT, {}, payload, started)
        return JSONResponse(payload)

    def _data_route(path: str) -> None:
        handler = _HANDLERS[path]

        @router.post(path, name=path.rsplit("/", 1)[-1])
        async def data_call(request: Request) -> JSONResponse:
            started = time.perf_counter()
            body = await _body(request)
            if body is None:
                return _bad_request()
            data: Any = None
            fault = state.faults.take(path)
            if fault is not None:
                if fault == 305:
                    state.sessions.expire()
                payload = _envelope(state, body, fail_code=fault)
            elif not state.sessions.check(_token(request)):
                payload = _envelope(state, body, fail_code=305, message="USER_MUST_RELOGIN")
            elif state.enforce_limits and not state.limits.take(path):
                payload = _envelope(state, body, fail_code=407, message="ACCESS_FREQUENCY_IS_TOO_HIGH")
            else:
                try:
                    data = handler(state, body)
                    payload = _envelope(state, body, data=data)
                except NbError as error:
                    payload = _envelope(state, body, fail_code=error.fail_code, message=error.message)
            _finish(path, body, payload, started, data)
            return JSONResponse(payload)

    for path in _HANDLERS:
        _data_route(path)
    return router


def build_control_router(state: SimState) -> APIRouter:
    router = APIRouter(prefix="/sim", tags=["simulator control"])

    @router.get("/status")
    def status() -> dict[str, Any]:
        model = state.model
        first, last = model.first_ms(), model.last_ms()

        def iso(value: int | None) -> str | None:
            return None if value is None else datetime.fromtimestamp(value / 1000, tz=state.zone).isoformat()

        return {
            "clock": {
                "now": state.clock.now().astimezone(state.zone).isoformat(),
                "currentTime": state.clock.now_ms(),
                "speed": state.clock.speed,
            },
            "data": {
                "files": model.files,
                "first": iso(first),
                "last": iso(last),
                "covered_days": len(model.covered_dates()),
                "unknown_inverter_states": model.unknown_states,
            },
            "plants": [
                {
                    "plantCode": plant.code,
                    "plantName": plant.name,
                    "devices": [
                        {
                            "id": d.id,
                            "devName": d.name,
                            "devTypeId": d.dev_type_id,
                            "esnCode": d.esn_code,
                            "rows": len(d.series.times),
                            "pv_inputs": len(d.pv_inputs),
                        }
                        for d in plant.devices
                    ],
                }
                for plant in model.plants
            ],
            "session": {"logins": state.sessions.logins},
            "enforce_limits": state.enforce_limits,
            "limits": state.limits.usage(),
            "faults": state.faults.pending(),
        }

    @router.post("/clock")
    def set_clock(body: dict[str, Any]) -> dict[str, Any]:
        at = body.get("at")
        speed = body.get("speed")
        moment = datetime.fromisoformat(at) if isinstance(at, str) and at.strip() else None
        if moment is not None and moment.tzinfo is None:
            moment = moment.replace(tzinfo=state.zone)
        state.clock.set(moment, None if speed is None else float(speed))
        return {"now": state.clock.now().astimezone(state.zone).isoformat(), "speed": state.clock.speed}

    @router.post("/faults")
    def add_fault(body: dict[str, Any]) -> dict[str, Any]:
        fault = Fault(
            fail_code=int(body.get("failCode", 407)),
            remaining=max(int(body.get("count", 1)), 1),
            path=str(body.get("path", "*")),
        )
        state.faults.add(fault)
        return {"faults": state.faults.pending()}

    @router.delete("/faults")
    def clear_faults() -> dict[str, Any]:
        state.faults.clear()
        return {"faults": []}

    @router.post("/expire-token")
    def expire_token() -> dict[str, str]:
        state.sessions.expire()
        return {"status": "expired"}

    @router.get("/calls")
    def calls(last: int = 100) -> dict[str, Any]:
        return state.calls.snapshot(max(1, min(last, 500)))

    return router


def build_app(state: SimState, *, control_enabled: bool = True) -> FastAPI:
    app = FastAPI(
        title="FusionSolar Northbound API simulator",
        description="Serves the SmartPVMS NBI Basic APIs from FusionSolar xlsx reports. Demo only.",
    )
    app.state.sim = state
    app.include_router(build_thirddata_router(state))
    if control_enabled:
        app.include_router(build_control_router(state))

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "currentTime": state.clock.now_ms(),
            "devices": len(state.model.devices),
        }

    return app


__all__ = ["SMART_LOGGER", "NbError", "SimState", "build_app"]
