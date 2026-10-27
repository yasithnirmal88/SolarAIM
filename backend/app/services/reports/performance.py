"""Daily performance ratio, string energy lost, and its value in LKR.

Everything comes from stored telemetry and the effective baseline; nothing is
estimated when an input is missing. Each figure is ``None`` with a note instead.

Formulas (per plant-local calendar day):

* Insolation H (kWh/m²) = trapezoidal integral of plant irradiance (W/m²) over
  the day / 1000. Two consecutive samples more than 30 minutes apart are not
  joined (the gap counts as no data).
* PR = E / (P_dc × H / G_stc), with E the day's yield (largest
  ``daily_yield_kwh``), P_dc the configured DC capacity (kWp) and
  G_stc = 1 kW/m². So PR = E / (P_dc × H).
* Energy lost by a string = Σ over its readings that are below the low-current
  threshold (actual / expected < ``low_current_ratio``, irradiance at least
  ``eval_min_irradiance_w_m2``) of (expected − actual current) × voltage × Δt.
  Expected current is the baseline value for that string, hour, month and
  irradiance bucket. Voltage is the string's own reading, or, when it is
  missing or zero (an open string), the median voltage of the plant's other
  strings at the same timestamp. Δt is the time to the string's next reading,
  capped at 15 minutes.
* LKR = kWh lost × tariff (LKR/kWh). Shown only when a tariff is configured.
"""

import bisect
import statistics
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationError
from app.models.telemetry.readings import EnvironmentReading, StringReading
from app.repositories.assets import AssetRepository
from app.repositories.telemetry import TelemetryRepository
from app.services.baseline.lookup import BaselineLookup, ExpectedCurrent
from app.services.configuration.service import ConfigurationService
from app.services.economics.config import DC_CAPACITY, TARIFF

MAX_DAYS = 31
LOSS_INTERVAL_CAP = timedelta(minutes=15)
INSOLATION_GAP_CAP = timedelta(minutes=30)

PrNote = Literal["capacity_unset", "no_yield", "no_irradiance"]
LossNote = Literal["no_string_readings", "no_irradiance", "no_baseline"]


@dataclass(frozen=True)
class StringLoss:
    string_id: uuid.UUID
    string_code: str
    inverter_code: str
    lost_kwh: float
    low_minutes: float
    worst_ratio: float | None
    lost_lkr: float | None


@dataclass(frozen=True)
class DayPerformance:
    day: date
    yield_kwh: float | None
    insolation_kwh_m2: float | None
    pr: float | None
    pr_note: PrNote | None
    expected_kwh: float | None
    lost_kwh: float | None
    lost_lkr: float | None
    loss_note: LossNote | None
    judged_readings: int
    string_readings: int
    strings: list[StringLoss] = field(default_factory=list)


@dataclass(frozen=True)
class PerformanceReport:
    plant_id: uuid.UUID
    plant_name: str
    timezone: str
    first_day: date
    end_day: date
    tariff_lkr_per_kwh: float | None
    dc_capacity_kwp: float | None
    low_current_ratio: float
    days: list[DayPerformance]


def insolation_kwh_m2(points: list[tuple[datetime, float | None]]) -> float | None:
    """Trapezoidal integral of irradiance; ``None`` when no two samples can be joined."""
    total = 0.0
    joined = False
    ordered = sorted(points, key=lambda point: point[0])
    for (left_at, left), (right_at, right) in zip(ordered, ordered[1:]):
        gap = right_at - left_at
        if left is None or right is None or gap > INSOLATION_GAP_CAP or gap.total_seconds() <= 0:
            continue
        hours = gap.total_seconds() / 3600
        total += (max(left, 0.0) + max(right, 0.0)) / 2 * hours / 1000
        joined = True
    return total if joined else None


def performance_ratio(
    yield_kwh: float | None, capacity_kwp: float | None, insolation: float | None
) -> tuple[float | None, PrNote | None]:
    if capacity_kwp is None:
        return None, "capacity_unset"
    if yield_kwh is None:
        return None, "no_yield"
    if insolation is None or insolation <= 0:
        return None, "no_irradiance"
    return yield_kwh / (capacity_kwp * insolation), None


class _Irradiance:
    """Nearest plant irradiance within the environment match tolerance."""

    def __init__(self, rows: list[EnvironmentReading], tolerance: timedelta) -> None:
        self._times = [row.observed_at for row in rows]
        self._values = [row.irradiance_w_m2 for row in rows]
        self._tolerance = tolerance

    def at(self, observed_at: datetime) -> float | None:
        index = bisect.bisect_left(self._times, observed_at)
        best: tuple[timedelta, float | None] | None = None
        for candidate in (index - 1, index):
            if 0 <= candidate < len(self._times):
                distance = abs(self._times[candidate] - observed_at)
                if distance <= self._tolerance and (best is None or distance < best[0]):
                    best = (distance, self._values[candidate])
        return None if best is None else best[1]


@dataclass
class _StringDay:
    lost_kwh: float = 0.0
    low_minutes: float = 0.0
    worst_ratio: float | None = None


@dataclass
class _Day:
    readings: int = 0
    judged: int = 0
    with_irradiance: int = 0
    expected_kwh: float = 0.0
    strings: dict[uuid.UUID, _StringDay] = field(default_factory=dict)


class PerformanceService:
    def __init__(
        self, application: Session, telemetry: Session, settings: Settings
    ) -> None:
        self._application = application
        self._assets = AssetRepository(application)
        self._telemetry = TelemetryRepository(telemetry)
        self._configuration = ConfigurationService(application)
        self._settings = settings

    def daily(
        self, plant_id: uuid.UUID, first_day: date, end_day: date
    ) -> PerformanceReport:
        """Days in ``[first_day, end_day)`` (plant-local), at most 31."""
        plant = self._assets.get_plant(plant_id)
        if plant is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        if end_day <= first_day:
            raise ValidationError("to must be after from")
        if (end_day - first_day).days > MAX_DAYS:
            raise ValidationError(f"range longer than {MAX_DAYS} days")
        zone = ZoneInfo(plant.timezone)
        start = datetime.combine(first_day, time(), tzinfo=zone)
        end = datetime.combine(end_day, time(), tzinfo=zone)
        tariff = self._configuration.economics_value(TARIFF)
        capacity = self._configuration.economics_value(DC_CAPACITY)

        yields = dict(
            self._telemetry.daily_yield_in_range(plant_id, start, end, plant.timezone)
        )
        environment = self._telemetry.environment_readings_in_range(plant_id, start, end)
        env_by_day: dict[date, list[tuple[datetime, float | None]]] = defaultdict(list)
        for row in environment:
            env_by_day[row.observed_at.astimezone(zone).date()].append(
                (row.observed_at, row.irradiance_w_m2)
            )
        irradiance = _Irradiance(
            environment,
            timedelta(minutes=self._settings.environment_match_tolerance_minutes),
        )

        inverters = {inverter.id: inverter for inverter in self._assets.list_inverters(plant_id)}
        strings = self._assets.list_strings_for_plant(plant_id)
        by_id = {solar_string.id: solar_string for solar_string in strings}
        readings = self._telemetry.string_readings_for_strings_in_range(
            list(by_id), start, end
        )
        days = self._string_days(plant_id, readings, irradiance, zone)

        result: list[DayPerformance] = []
        day = first_day
        while day < end_day:
            yield_kwh = yields.get(day)
            insolation = insolation_kwh_m2(env_by_day.get(day, []))
            pr, pr_note = performance_ratio(yield_kwh, capacity, insolation)
            tally = days.get(day, _Day())
            loss_note: LossNote | None = None
            if tally.readings == 0:
                loss_note = "no_string_readings"
            elif tally.with_irradiance == 0:
                loss_note = "no_irradiance"
            elif tally.judged == 0:
                loss_note = "no_baseline"
            losses: list[StringLoss] = []
            for string_id, string_day in tally.strings.items():
                if string_day.lost_kwh <= 0:
                    continue
                solar_string = by_id[string_id]
                inverter = inverters.get(solar_string.inverter_id)
                losses.append(
                    StringLoss(
                        string_id=string_id,
                        string_code=solar_string.code,
                        inverter_code="" if inverter is None else inverter.code,
                        lost_kwh=string_day.lost_kwh,
                        low_minutes=string_day.low_minutes,
                        worst_ratio=string_day.worst_ratio,
                        lost_lkr=None if tariff is None else string_day.lost_kwh * tariff,
                    )
                )
            losses.sort(key=lambda loss: (-loss.lost_kwh, loss.inverter_code, loss.string_code))
            lost = None if loss_note is not None else sum(loss.lost_kwh for loss in losses)
            result.append(
                DayPerformance(
                    day=day,
                    yield_kwh=yield_kwh,
                    insolation_kwh_m2=insolation,
                    pr=pr,
                    pr_note=pr_note,
                    expected_kwh=None if loss_note is not None else tally.expected_kwh,
                    lost_kwh=lost,
                    lost_lkr=None if lost is None or tariff is None else lost * tariff,
                    loss_note=loss_note,
                    judged_readings=tally.judged,
                    string_readings=tally.readings,
                    strings=losses,
                )
            )
            day += timedelta(days=1)
        return PerformanceReport(
            plant_id=plant.id,
            plant_name=plant.name,
            timezone=plant.timezone,
            first_day=first_day,
            end_day=end_day,
            tariff_lkr_per_kwh=tariff,
            dc_capacity_kwp=capacity,
            low_current_ratio=self._settings.low_current_ratio,
            days=result,
        )

    def _string_days(
        self,
        plant_id: uuid.UUID,
        readings: list[StringReading],
        irradiance: _Irradiance,
        zone: ZoneInfo,
    ) -> dict[date, _Day]:
        lookup = BaselineLookup(self._application, plant_id, self._settings)
        voltages: dict[datetime, list[float]] = defaultdict(list)
        for reading in readings:
            if reading.voltage_v is not None and reading.voltage_v > 0:
                voltages[reading.observed_at].append(reading.voltage_v)
        median_voltage = {at: statistics.median(values) for at, values in voltages.items()}
        min_irradiance = self._settings.eval_min_irradiance_w_m2
        low_ratio = self._settings.low_current_ratio
        days: dict[date, _Day] = defaultdict(_Day)
        by_string: dict[uuid.UUID, list[StringReading]] = defaultdict(list)
        for reading in readings:
            by_string[reading.string_id].append(reading)
        for string_id, rows in by_string.items():
            for index, reading in enumerate(rows):
                day = days[reading.observed_at.astimezone(zone).date()]
                day.readings += 1
                g = irradiance.at(reading.observed_at)
                if g is None or g < min_irradiance:
                    continue
                day.with_irradiance += 1
                found = lookup.expected(string_id, reading.observed_at, g)
                if not isinstance(found, ExpectedCurrent) or found.expected_current_a <= 0:
                    continue
                voltage = reading.voltage_v
                if voltage is None or voltage <= 0:
                    voltage = median_voltage.get(reading.observed_at)
                if voltage is None:
                    continue
                if index + 1 < len(rows):
                    step = rows[index + 1].observed_at - reading.observed_at
                elif index > 0:
                    step = reading.observed_at - rows[index - 1].observed_at
                else:
                    step = LOSS_INTERVAL_CAP
                hours = min(step, LOSS_INTERVAL_CAP).total_seconds() / 3600
                day.judged += 1
                expected = found.expected_current_a
                day.expected_kwh += expected * voltage * hours / 1000
                ratio = reading.current_a / expected
                if ratio >= low_ratio:
                    continue
                string_day = day.strings.setdefault(string_id, _StringDay())
                string_day.lost_kwh += max(0.0, expected - reading.current_a) * voltage * hours / 1000
                string_day.low_minutes += hours * 60
                if string_day.worst_ratio is None or ratio < string_day.worst_ratio:
                    string_day.worst_ratio = ratio
        return days
