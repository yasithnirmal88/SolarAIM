"""Replay detection thresholds on stored September telemetry.

Run from ``backend/``::

    uv run python scripts/detection_threshold_study.py

The phase file drives the mock at x60. Re-ingesting a window with different
faulted values writes conflict rows, so this script scales current in memory
on the Phase 4 load instead. It reads the dev stores and writes nothing.
"""

import bisect
import math
import statistics
import sys
import time
import uuid
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time as time_of_day, timedelta
from operator import attrgetter
from zoneinfo import ZoneInfo

from sqlalchemy import event, select, text
from sqlalchemy.orm import Session

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

from app.core.config import Settings, get_settings  # noqa: E402
from app.database.application import get_application_session_factory  # noqa: E402
from app.database.telemetry import get_telemetry_session_factory  # noqa: E402
from app.models.telemetry.readings import (  # noqa: E402
    EnvironmentReading,
    InverterReading,
    StringReading,
)
from app.repositories.assets import AssetRepository  # noqa: E402
from app.scheduler.windows import floor_to_interval  # noqa: E402
from app.services.analysis.confirmation import (  # noqa: E402
    CycleOutcome,
    StateSnapshot,
    transition,
)
from app.services.analysis.evaluator import (  # noqa: E402
    CycleReading,
    Eligible,
    Ineligible,
    eligibility,
    outcome,
)
from app.services.baseline.lookup import (  # noqa: E402
    BaselineLookup,
    ExpectedCurrent,
    InsufficientBaseline,
)

STUDY_YEAR = 2026
STUDY_MONTH = 9
RATIOS = (0.6, 0.7, 0.8)
# None is the unfaulted replay. Other values multiply string current.
FACTORS = (None, 0.9, 0.7, 0.5, 0.0)
FAULT_LOCAL_START = time_of_day(10, 0)
FAULT_DURATION = timedelta(hours=2)
EVERY_NTH_MONITORED = 4
REASONS = (
    "not_monitored",
    "stale",
    "no_reading",
    "invalid_value",
    "no_environment",
    "night",
    "inverter_not_producing",
    "insufficient_baseline",
)


@dataclass(frozen=True, slots=True)
class StudyString:
    id: uuid.UUID
    inverter_id: uuid.UUID
    code: str
    inverter_code: str
    monitored: bool
    faulted: bool


@dataclass(frozen=True, slots=True)
class StoredReading:
    observed_at: datetime
    current_a: float
    quality: str


@dataclass(frozen=True, slots=True)
class EnvRow:
    observed_at: datetime
    source_key: str
    irradiance_w_m2: float | None


@dataclass(frozen=True, slots=True)
class Prepared:
    reading: CycleReading | None
    in_window: bool
    irradiance: float | None
    status: str | None
    baseline: ExpectedCurrent | InsufficientBaseline


@dataclass(slots=True)
class PreparedWindow:
    start: datetime
    end: datetime
    cycle_id: uuid.UUID
    local_date: date
    daylight: bool
    fault_start: datetime | None
    fault_end: datetime | None
    rows: list[Prepared]


@dataclass(frozen=True, slots=True)
class Scenario:
    ratio: float
    factor: float | None
    flags: int
    alerts: int
    false_alerts: int
    episodes: int
    alerted: int
    already_open: int
    cycles_to_alert: tuple[int, ...]


@dataclass(slots=True)
class PlantData:
    code: str
    timezone: str
    version: int | None
    strings: list[StudyString]
    readings: dict[uuid.UUID, list[StoredReading]]
    environment: list[EnvRow]
    statuses: dict[tuple[uuid.UUID, datetime], str | None]
    lookup: BaselineLookup
    reading_count: int


def _forbid_writes(session: Session) -> None:
    session.autoflush = False

    def _block_flush(
        active: Session, _flush_context: object, _instances: object
    ) -> None:
        if active.new or active.dirty or active.deleted:
            raise RuntimeError("detection threshold study must not write")

    event.listen(session, "before_flush", _block_flush)


def _month_start(year: int, month: int, zone: ZoneInfo) -> datetime:
    return datetime(year, month, 1, tzinfo=zone).astimezone(UTC)


_OBSERVED_AT = attrgetter("observed_at")


def _latest_before(
    rows: Sequence[StoredReading] | Sequence[EnvRow],
    start: datetime,
    end: datetime,
) -> StoredReading | EnvRow | None:
    index = bisect.bisect_left(rows, end, key=_OBSERVED_AT) - 1
    if index < 0:
        return None
    row = rows[index]
    if row.observed_at < start:
        return None
    return row


def _nearest_irradiance(
    environment: Sequence[EnvRow], moment: datetime, tolerance: timedelta
) -> float | None:
    lower = moment - tolerance
    upper = moment + tolerance
    start = bisect.bisect_left(environment, lower, key=_OBSERVED_AT)
    stop = bisect.bisect_right(environment, upper, key=_OBSERVED_AT)
    best: EnvRow | None = None
    best_key: tuple[float, datetime, str] | None = None
    for row in environment[start:stop]:
        delta = abs((row.observed_at - moment).total_seconds())
        key = (delta, row.observed_at, row.source_key)
        if best_key is None or key < best_key:
            best_key = key
            best = row
    if best is None:
        return None
    return best.irradiance_w_m2


def _scale(
    reading: CycleReading | None,
    factor: float | None,
    faulted: bool,
    fault_start: datetime | None,
    fault_end: datetime | None,
) -> CycleReading | None:
    if (
        reading is None
        or factor is None
        or not faulted
        or fault_start is None
        or fault_end is None
        or reading.observed_at < fault_start
        or reading.observed_at >= fault_end
    ):
        return reading
    return CycleReading(
        reading.observed_at,
        reading.current_a * factor,
        reading.quality,
    )


def _load_plant(
    application: Session,
    telemetry: Session,
    settings: Settings,
    plant_id: uuid.UUID,
    code: str,
    timezone: str,
) -> PlantData:
    assets = AssetRepository(application)
    inverter_codes = {
        inverter.id: inverter.code for inverter in assets.list_inverters(plant_id)
    }
    strings = [
        solar_string
        for inverter_id in inverter_codes
        for solar_string in assets.list_strings(inverter_id)
    ]
    monitored = sorted(
        (solar_string for solar_string in strings if solar_string.monitored),
        key=lambda solar_string: (
            inverter_codes[solar_string.inverter_id],
            solar_string.code,
        ),
    )
    faulted_ids = {
        solar_string.id
        for index, solar_string in enumerate(monitored)
        if index % EVERY_NTH_MONITORED == 0
    }
    study_strings = [
        StudyString(
            solar_string.id,
            solar_string.inverter_id,
            solar_string.code,
            inverter_codes[solar_string.inverter_id],
            solar_string.monitored,
            solar_string.id in faulted_ids,
        )
        for solar_string in sorted(strings, key=lambda solar_string: solar_string.id)
    ]
    lookup = BaselineLookup(application, plant_id, settings)
    zone = ZoneInfo(timezone)
    month_start = _month_start(STUDY_YEAR, STUDY_MONTH, zone)
    month_end = _month_start(STUDY_YEAR, STUDY_MONTH + 1, zone)
    stale = timedelta(minutes=settings.stale_tolerance_minutes)
    env_tolerance = timedelta(minutes=settings.environment_match_tolerance_minutes)
    load_start = month_start - stale - env_tolerance
    string_ids = [solar_string.id for solar_string in study_strings]
    readings: dict[uuid.UUID, list[StoredReading]] = {sid: [] for sid in string_ids}
    statement = (
        select(
            StringReading.string_id,
            StringReading.observed_at,
            StringReading.current_a,
            StringReading.quality,
        )
        .where(
            StringReading.string_id.in_(tuple(string_ids)),
            StringReading.observed_at >= load_start,
            StringReading.observed_at < month_end,
        )
        .order_by(
            StringReading.string_id,
            StringReading.observed_at,
            StringReading.reading_id,
        )
        .execution_options(yield_per=20000)
    )
    reading_count = 0
    for string_id, observed_at, current_a, quality in telemetry.execute(statement):
        readings[string_id].append(StoredReading(observed_at, current_a, quality))
        reading_count += 1
    environment = [
        EnvRow(observed_at, source_key, irradiance_w_m2)
        for observed_at, source_key, irradiance_w_m2 in telemetry.execute(
            select(
                EnvironmentReading.observed_at,
                EnvironmentReading.source_key,
                EnvironmentReading.irradiance_w_m2,
            )
            .where(
                EnvironmentReading.plant_id == plant_id,
                EnvironmentReading.observed_at >= load_start,
                EnvironmentReading.observed_at < month_end + env_tolerance,
            )
            .order_by(
                EnvironmentReading.observed_at,
                EnvironmentReading.source_key,
            )
        )
    ]
    statuses: dict[tuple[uuid.UUID, datetime], str | None] = {}
    inverter_ids = tuple(inverter_codes)
    for inverter_id, observed_at, status_norm in telemetry.execute(
        select(
            InverterReading.inverter_id,
            InverterReading.observed_at,
            InverterReading.status_norm,
        )
        .where(
            InverterReading.inverter_id.in_(inverter_ids),
            InverterReading.observed_at >= month_start,
            InverterReading.observed_at < month_end,
        )
        .order_by(
            InverterReading.inverter_id,
            InverterReading.observed_at,
            InverterReading.source_key,
        )
    ):
        statuses[(inverter_id, observed_at)] = status_norm
    return PlantData(
        code,
        timezone,
        None,
        study_strings,
        readings,
        environment,
        statuses,
        lookup,
        reading_count,
    )


def _prepare(plant: PlantData, settings: Settings) -> list[PreparedWindow]:
    zone = ZoneInfo(plant.timezone)
    interval = timedelta(minutes=settings.cycle_interval_minutes)
    stale = timedelta(minutes=settings.stale_tolerance_minutes)
    env_tolerance = timedelta(minutes=settings.environment_match_tolerance_minutes)
    month_start = floor_to_interval(
        _month_start(STUDY_YEAR, STUDY_MONTH, zone),
        settings.cycle_interval_minutes,
    )
    if month_start < _month_start(STUDY_YEAR, STUDY_MONTH, zone):
        month_start += interval
    last_reading = max(
        (
            reading.observed_at
            for rows in plant.readings.values()
            for reading in rows
            if reading.observed_at >= month_start
        ),
        default=None,
    )
    if last_reading is None:
        return []
    last_day = last_reading.astimezone(zone).date()
    month_end = datetime.combine(
        last_day + timedelta(days=1), time_of_day(), tzinfo=zone
    ).astimezone(UTC)
    windows: list[PreparedWindow] = []
    cursor = month_start
    index = 0
    dummies = {
        solar_string.id: InsufficientBaseline(solar_string.id, None)
        for solar_string in plant.strings
    }
    while cursor < month_end:
        end = cursor + interval
        local = cursor.astimezone(zone)
        fault_start = datetime.combine(local.date(), FAULT_LOCAL_START, tzinfo=zone)
        fault_end = fault_start + FAULT_DURATION
        fault_start_utc = fault_start.astimezone(UTC)
        fault_end_utc = fault_end.astimezone(UTC)
        overlaps = cursor < fault_end_utc and end > fault_start_utc
        env_row = _latest_before(plant.environment, cursor, end)
        daylight = (
            env_row is not None
            and env_row.irradiance_w_m2 is not None
            and env_row.irradiance_w_m2 >= settings.eval_min_irradiance_w_m2
        )
        rows: list[Prepared] = []
        for solar_string in plant.strings:
            stored = _latest_before(
                plant.readings[solar_string.id], cursor - stale, end
            )
            reading = None
            in_window = False
            irradiance = None
            status = None
            baseline: ExpectedCurrent | InsufficientBaseline = dummies[solar_string.id]
            if stored is not None:
                reading = CycleReading(
                    stored.observed_at, stored.current_a, stored.quality
                )
                in_window = stored.observed_at >= cursor
            if in_window and reading is not None:
                irradiance = _nearest_irradiance(
                    plant.environment, reading.observed_at, env_tolerance
                )
                status = plant.statuses.get(
                    (solar_string.inverter_id, reading.observed_at)
                )
                baseline = plant.lookup.expected(
                    solar_string.id, reading.observed_at, irradiance
                )
                if plant.version is None:
                    plant.version = baseline.version
            rows.append(Prepared(reading, in_window, irradiance, status, baseline))
        windows.append(
            PreparedWindow(
                cursor,
                end,
                uuid.UUID(int=index + 1),
                local.date(),
                daylight,
                fault_start_utc if overlaps else None,
                fault_end_utc if overlaps else None,
                rows,
            )
        )
        cursor = end
        index += 1
    return windows


def _siblings(
    plant: PlantData,
    window: PreparedWindow,
    factor: float | None,
    groups: dict[uuid.UUID, list[int]],
) -> list[list[float]]:
    values: list[float | None] = [None] * len(plant.strings)
    for index, solar_string in enumerate(plant.strings):
        prepared = window.rows[index]
        if not prepared.in_window:
            continue
        reading = _scale(
            prepared.reading,
            factor,
            solar_string.faulted,
            window.fault_start,
            window.fault_end,
        )
        if (
            solar_string.monitored
            and reading is not None
            and math.isfinite(reading.current_a)
            and reading.current_a >= 0
        ):
            values[index] = reading.current_a
    sibling_lists: list[list[float]] = []
    for index, solar_string in enumerate(plant.strings):
        sibling_lists.append(
            [
                current
                for other in groups[solar_string.inverter_id]
                if other != index and (current := values[other]) is not None
            ]
        )
    return sibling_lists


def _apply(
    states: dict[uuid.UUID, dict[str, StateSnapshot]],
    string_id: uuid.UUID,
    kind: CycleOutcome,
    fingerprint: str | None,
    cycle_id: uuid.UUID,
    window_start: datetime,
    interval: timedelta,
) -> tuple[str, ...]:
    rows = states.setdefault(string_id, {})
    targets = [
        name
        for name, snapshot in rows.items()
        if snapshot.state != "none" and name != fingerprint
    ]
    if fingerprint is not None:
        rows.setdefault(fingerprint, StateSnapshot("none", 0))
        targets.append(fingerprint)
    elif not targets:
        return ()
    effects: list[str] = []
    for name in targets:
        after, row_effects = transition(
            rows[name],
            kind,
            fingerprint,
            name,
            cycle_id,
            window_start,
            interval,
        )
        rows[name] = after
        effects.extend(row_effects)
    return tuple(effects)


def _verdicts(
    plant: PlantData,
    windows: Sequence[PreparedWindow],
    settings: Settings,
    groups: dict[uuid.UUID, list[int]],
    factor: float | None,
    reasons: Counter[str] | None,
) -> list[list[tuple[Eligible | Ineligible, list[float]]]]:
    """Eligibility does not depend on the ratio, so each factor is judged once."""
    cached: list[list[tuple[Eligible | Ineligible, list[float]]]] = []
    for window in windows:
        siblings = _siblings(plant, window, factor, groups)
        row: list[tuple[Eligible | Ineligible, list[float]]] = []
        for index, solar_string in enumerate(plant.strings):
            prepared = window.rows[index]
            reading = _scale(
                prepared.reading,
                factor,
                solar_string.faulted,
                window.fault_start,
                window.fault_end,
            )
            verdict = eligibility(
                monitored=solar_string.monitored,
                window_start=window.start,
                window_end=window.end,
                reading=reading,
                irradiance_w_m2=prepared.irradiance,
                inverter_status=prepared.status,
                baseline=prepared.baseline,
                stale_tolerance_minutes=settings.stale_tolerance_minutes,
                eval_min_irradiance_w_m2=settings.eval_min_irradiance_w_m2,
                zero_current_a=settings.zero_current_a,
            )
            if reasons is not None:
                if isinstance(verdict, Eligible):
                    reasons["eligible"] += 1
                else:
                    reasons[verdict.reason] += 1
            row.append((verdict, siblings[index]))
        cached.append(row)
    return cached


def _run_ratio(
    plant: PlantData,
    windows: Sequence[PreparedWindow],
    settings: Settings,
    factor: float | None,
    ratio: float,
    cached: Sequence[Sequence[tuple[Eligible | Ineligible, list[float]]]],
) -> Scenario:
    interval = timedelta(minutes=settings.cycle_interval_minutes)
    states: dict[uuid.UUID, dict[str, StateSnapshot]] = {}
    flags = 0
    alerts = 0
    false_alerts = 0
    alerted: dict[tuple[uuid.UUID, date], int] = {}
    already: set[tuple[uuid.UUID, date]] = set()
    episode_cycle: dict[tuple[uuid.UUID, date], int] = {}
    dates = {window.local_date for window in windows}
    episodes = sum(solar_string.faulted for solar_string in plant.strings) * len(dates)
    for window, row in zip(windows, cached, strict=True):
        for solar_string, (verdict, siblings) in zip(plant.strings, row, strict=True):
            fingerprint = None
            kind: CycleOutcome = "ineligible"
            if isinstance(verdict, Eligible):
                result = outcome(
                    verdict,
                    siblings,
                    zero_current_a=settings.zero_current_a,
                    zero_current_sibling_min_a=settings.zero_current_sibling_min_a,
                    low_current_ratio=ratio,
                    high_current_ratio=settings.high_current_ratio,
                    low_current_high_severity_ratio=(
                        settings.low_current_high_severity_ratio
                    ),
                )
                fingerprint = result.fingerprint
                kind = result.outcome
            effects = _apply(
                states,
                solar_string.id,
                kind,
                fingerprint,
                window.cycle_id,
                window.start,
                interval,
            )
            confirmed = sum(effect == "confirmed" for effect in effects)
            refreshed = any(effect == "refreshed" for effect in effects)
            if solar_string.monitored and window.daylight:
                flags += sum(effect == "flagged" for effect in effects)
                alerts += confirmed
                if confirmed and not solar_string.faulted:
                    false_alerts += confirmed
            if solar_string.faulted and window.fault_start is not None:
                key = (solar_string.id, window.local_date)
                episode_cycle[key] = episode_cycle.get(key, 0) + 1
                if confirmed and key not in alerted:
                    alerted[key] = episode_cycle[key]
                    already.discard(key)
                elif refreshed and key not in alerted:
                    already.add(key)
    return Scenario(
        ratio,
        factor,
        flags,
        alerts,
        false_alerts,
        episodes,
        len(alerted),
        len(already),
        tuple(alerted.values()),
    )


def _fmt_factor(factor: float | None) -> str:
    return "none" if factor is None else f"{factor:.1f}"


def _fmt_rate(count: int, hours: float) -> str:
    if hours <= 0:
        return "-"
    return f"{count / hours:.2f}"


def _fmt_share(alerted: int, episodes: int) -> str:
    if episodes <= 0:
        return "-"
    return f"{alerted / episodes:.1%}"


def _fmt_median(cycles: Sequence[int]) -> str:
    if not cycles:
        return "-"
    median = statistics.median(cycles)
    if median == int(median):
        return str(int(median))
    return f"{median:.1f}"


def _report(
    plant: PlantData, settings: Settings, windows: Sequence[PreparedWindow]
) -> list[str]:
    groups: dict[uuid.UUID, list[int]] = defaultdict(list)
    for index, solar_string in enumerate(plant.strings):
        groups[solar_string.inverter_id].append(index)
    reasons: Counter[str] = Counter()
    scenarios: list[Scenario] = []
    for factor in FACTORS:
        started = time.perf_counter()
        print(f"{plant.code} factor={_fmt_factor(factor)}", file=sys.stderr)
        cached = _verdicts(
            plant,
            windows,
            settings,
            groups,
            factor,
            reasons if factor is None else None,
        )
        for ratio in RATIOS:
            scenarios.append(
                _run_ratio(plant, windows, settings, factor, ratio, cached)
            )
        elapsed = time.perf_counter() - started
        print(f"  {elapsed:.1f}s", file=sys.stderr)
    scenarios.sort(
        key=lambda scenario: (scenario.ratio, FACTORS.index(scenario.factor))
    )
    daylight = sum(window.daylight for window in windows)
    hours = daylight * settings.cycle_interval_minutes / 60
    dates = sorted({window.local_date for window in windows})
    fault_windows = sum(window.fault_start is not None for window in windows)
    monitored = sum(solar_string.monitored for solar_string in plant.strings)
    faulted = [solar_string for solar_string in plant.strings if solar_string.faulted]
    days = len(dates)
    per_day = fault_windows // days if days else 0
    lines = [
        f"## {plant.code}",
        "",
        f"- Timezone: {plant.timezone}",
        f"- Local days: {dates[0].isoformat()} .. {dates[-1].isoformat()} ({days})",
        f"- Windows: {len(windows)}; daylight: {daylight} "
        f"({hours:.1f} h, irradiance >= {settings.eval_min_irradiance_w_m2:g} W/m2)",
        f"- Readings loaded: {plant.reading_count}",
        f"- Baseline version: {plant.version}",
        f"- Monitored strings: {monitored}; faulted: {len(faulted)} "
        f"(every {EVERY_NTH_MONITORED}th by inverter code, string code)",
        f"- Fault: {FAULT_LOCAL_START.strftime('%H:%M')} local for "
        f"{int(FAULT_DURATION.total_seconds() // 3600)} h "
        f"({per_day} windows each day). Current is multiplied on "
        "[start, end), the same rule as the mock.",
        "- Held fixed: "
        f"zero_current_a={settings.zero_current_a:g}, "
        f"zero_current_sibling_min_a={settings.zero_current_sibling_min_a:g}, "
        f"high_current_ratio={settings.high_current_ratio:g}, "
        "low_current_high_severity_ratio="
        f"{settings.low_current_high_severity_ratio:g}, "
        f"stale_tolerance_minutes={settings.stale_tolerance_minutes}, "
        f"confirmation cycles=2",
        "- The baseline was built from the same days (in-sample), so "
        "false-alert counts are a lower bound.",
        "",
        "Flags/h and alerts/h sum `flagged` and `confirmed` effects on "
        "monitored strings over daylight windows. Faulted share alerted is "
        "the share of faulted string-days with a `confirmed` effect during "
        "the fault. Median cycles to alert counts fault windows from the "
        "start until that effect. False alerts/day counts `confirmed` "
        "effects on unfaulted monitored strings in daylight, divided by "
        "local days. A factor of `none` scales nothing, so every monitored "
        "string is unfaulted.",
        "",
        "| Ratio | Factor | Flags/h | Alerts/h | Faulted share alerted | "
        "Median cycles to alert | False alerts/day |",
        "|---|---|---|---|---|---|---|",
    ]
    for scenario in scenarios:
        if scenario.factor is None:
            false_alerts = scenario.alerts
        else:
            false_alerts = scenario.false_alerts
        lines.append(
            "| "
            + " | ".join(
                (
                    f"{scenario.ratio:.2f}",
                    _fmt_factor(scenario.factor),
                    _fmt_rate(scenario.flags, hours),
                    _fmt_rate(scenario.alerts, hours),
                    "-" if scenario.factor is None else _fmt_share(
                        scenario.alerted, scenario.episodes
                    ),
                    "-" if scenario.factor is None else _fmt_median(
                        scenario.cycles_to_alert
                    ),
                    _fmt_rate(false_alerts, days) if days else "-",
                )
            )
            + " |"
        )
    eligible = reasons.pop("eligible", 0)
    evaluations = eligible + sum(reasons.values())
    lines.extend(
        [
            "",
            "Ineligibility is counted once on the stored currents. It does not "
            f"depend on the ratio or the fault factor. Evaluations: {evaluations}. "
            f"Eligible: {eligible}.",
            "",
            "| Reason | Count |",
            "|---|---|",
        ]
    )
    ordered = list(REASONS)
    for reason in reasons:
        if reason not in ordered:
            ordered.append(reason)
    for reason in ordered:
        lines.append(f"| {reason} | {reasons[reason]} |")
    carried = [
        f"{scenario.ratio:.2f}/{_fmt_factor(scenario.factor)}: {scenario.already_open}"
        for scenario in scenarios
        if scenario.factor is not None and scenario.already_open
    ]
    if carried:
        lines.extend(
            [
                "",
                "Faulted string-days that only refreshed an alert already open "
                "before the fault, and did not emit a new `confirmed` during it: "
                + "; ".join(carried)
                + ".",
            ]
        )
    lines.append("")
    return lines


def main() -> int:
    settings = get_settings()
    application = get_application_session_factory()()
    telemetry = get_telemetry_session_factory()()
    _forbid_writes(application)
    _forbid_writes(telemetry)
    application.execute(text("SET TRANSACTION READ ONLY"))
    telemetry.execute(text("SET TRANSACTION READ ONLY"))
    try:
        plants: list[PlantData] = []
        for plant in AssetRepository(application).list_plants():
            if not plant.active:
                continue
            print(f"loading {plant.code}", file=sys.stderr)
            plants.append(
                _load_plant(
                    application,
                    telemetry,
                    settings,
                    plant.id,
                    plant.code,
                    plant.timezone,
                )
            )
    finally:
        application.rollback()
        telemetry.rollback()
        application.close()
        telemetry.close()
    lines = [
        "# Detection threshold study",
        "",
        "In-memory replay of stored telemetry. Nothing was written to either database.",
        "",
    ]
    for plant in plants:
        print(f"preparing {plant.code}", file=sys.stderr)
        windows = _prepare(plant, settings)
        if not windows:
            lines.extend([f"## {plant.code}", "", "No September readings.", ""])
            continue
        lines.extend(_report(plant, settings, windows))
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
