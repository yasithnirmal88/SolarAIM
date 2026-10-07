"""Read-time view over the series store. Uncovered local days loop the covered ones."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from mock_fusionsolar.loader.xlsx import Value
from mock_fusionsolar.model.series import TimeSeriesStore

_ONE_DAY = timedelta(days=1)


@dataclass(frozen=True)
class ReplayedObservation:
    observed_at: datetime
    values: dict[str, Value]
    replayed: bool


def query_replayed(
    store: TimeSeriesStore,
    device_id: str,
    start: datetime,
    end: datetime,
    *,
    plant_timezone: str,
) -> list[ReplayedObservation]:
    """Observations in [start, end), real on covered days, shifted copies elsewhere."""
    covered = store.coverage(device_id)
    if not covered or start >= end:
        return []
    zone = ZoneInfo(plant_timezone)
    covered_set = set(covered)
    rows: list[ReplayedObservation] = []
    day = start.astimezone(zone).date()
    while _midnight(day, zone) < end:
        day_start = max(start, _midnight(day, zone))
        day_end = min(end, _midnight(day + _ONE_DAY, zone))
        if day in covered_set:
            rows.extend(_real(store, device_id, day_start, day_end))
        else:
            rows.extend(
                _shifted(store, device_id, day_start, day_end, day, covered, zone)
            )
        day += _ONE_DAY
    return rows


def source_day(day: date, covered: list[date]) -> date:
    """The covered local day served for this date; covered must be sorted."""
    return covered[(day - covered[0]).days % len(covered)]


def _real(
    store: TimeSeriesStore, device_id: str, start: datetime, end: datetime
) -> list[ReplayedObservation]:
    return [
        ReplayedObservation(point.observed_at, point.values, replayed=False)
        for point in store.query(device_id, start, end)
    ]


def _shifted(
    store: TimeSeriesStore,
    device_id: str,
    start: datetime,
    end: datetime,
    day: date,
    covered: list[date],
    zone: ZoneInfo,
) -> list[ReplayedObservation]:
    days = (day - source_day(day, covered)).days
    points = store.query(
        device_id, _shift(start, -days, zone), _shift(end, -days, zone)
    )
    return [
        ReplayedObservation(
            _shift(point.observed_at, days, zone), point.values, replayed=True
        )
        for point in points
    ]


def _shift(moment: datetime, days: int, zone: ZoneInfo) -> datetime:
    """Move by whole local days, keeping the local wall-clock time."""
    local = moment.astimezone(zone).replace(tzinfo=None)
    return (local + timedelta(days=days)).replace(tzinfo=zone)


def _midnight(day: date, zone: ZoneInfo) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=zone)
