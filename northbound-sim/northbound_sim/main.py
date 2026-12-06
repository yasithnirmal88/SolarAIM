"""Process entry: load reports, start the clock, build the app."""

import logging
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import FastAPI

from northbound_sim.api import SimState, build_app
from northbound_sim.clock import SimClock, WallClock
from northbound_sim.model import SimModel, load_model, report_paths
from northbound_sim.session import SessionStore
from northbound_sim.settings import Settings, get_settings

logger = logging.getLogger("northbound_sim")


def default_start(model: SimModel, timezone: str) -> datetime:
    """12:00 plant-local on the last covered day, never after the last row."""
    zone = ZoneInfo(timezone)
    last_ms = model.last_ms()
    days = model.covered_dates()
    if last_ms is None or not days:
        return datetime.now(UTC)
    noon = datetime.combine(days[-1], time(12, 0), tzinfo=zone)
    last = datetime.fromtimestamp(last_ms / 1000, tz=zone) + timedelta(minutes=5)
    return min(noon, last)


def create_app(settings: Settings | None = None, wall_clock: WallClock | None = None) -> FastAPI:
    resolved = settings or get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    paths = report_paths(resolved.reports_dir)
    logger.info("loading %d report file(s) from %s", len(paths), resolved.reports_dir)
    model = load_model(
        paths,
        resolved.plant_timezone,
        plant_code=resolved.plant_code,
        capacity_kwp=resolved.plant_capacity_kwp,
        address=resolved.plant_address,
    )
    start = resolved.clock_start or default_start(model, resolved.plant_timezone)
    if start.tzinfo is None:
        start = start.replace(tzinfo=ZoneInfo(resolved.plant_timezone))
    clock = SimClock(start, resolved.clock_speed, wall_clock)
    sessions = SessionStore(
        resolved.user_name.get_secret_value(),
        resolved.system_code.get_secret_value(),
        resolved.token_ttl_seconds,
    )
    state = SimState(
        model,
        clock,
        sessions,
        timezone=resolved.plant_timezone,
        enforce_limits=resolved.enforce_limits,
        data_delay_seconds=resolved.data_delay_seconds,
    )
    for plant in model.plants:
        logger.info(
            "plant %s %r devices=%s",
            plant.code,
            plant.name,
            ", ".join(f"{d.name}(id={d.id},type={d.dev_type_id},rows={len(d.series.times)})" for d in plant.devices),
        )
    if model.unknown_states:
        logger.warning("unmapped inverter status texts: %s", model.unknown_states)
    logger.info(
        "clock starts at %s speed=%s enforce_limits=%s",
        clock.now().astimezone(ZoneInfo(resolved.plant_timezone)).isoformat(),
        clock.speed,
        resolved.enforce_limits,
    )
    return build_app(state, control_enabled=resolved.control_enabled)


def app_factory() -> FastAPI:
    return create_app()
