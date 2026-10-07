"""Plant readings for one half-open window.

Pages hold at most PAGE_ROW_LIMIT rows across strings, inverters, environment,
and plant. Every observed_at stays on a single page.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from mock_fusionsolar.loader.xlsx import Value
from mock_fusionsolar.model.catalog import Catalog, DeviceType
from mock_fusionsolar.model.series import TimeSeriesStore
from mock_fusionsolar.replay.faults import FaultStore
from mock_fusionsolar.replay.query import query_replayed

PAGE_ROW_LIMIT = 5000

_LIST_FOR_TYPE = {
    DeviceType.STRING: "strings",
    DeviceType.INVERTER: "inverters",
    DeviceType.EMI: "environment",
    DeviceType.LOGGER: "plant",
}
_LISTS = ("strings", "inverters", "environment", "plant")


@dataclass(frozen=True)
class ServedReading:
    device_id: str
    observed_at: datetime
    values: dict[str, Value]
    replayed: bool


@dataclass(frozen=True)
class ReadingsSlice:
    strings: list[ServedReading]
    inverters: list[ServedReading]
    environment: list[ServedReading]
    plant: list[ServedReading]
    next_from: datetime | None


def query_plant_readings(
    catalog: Catalog,
    store: TimeSeriesStore,
    faults: FaultStore,
    plant_id: str,
    start: datetime,
    end: datetime,
    *,
    plant_timezone: str,
    limit: int = PAGE_ROW_LIMIT,
) -> ReadingsSlice:
    """Rows in [start, end). Faults scale string current and stored series stay put."""
    by_time: dict[datetime, dict[str, list[ServedReading]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for device in catalog.devices:
        if device.plant_id != plant_id or device.type not in _LIST_FOR_TYPE:
            continue
        list_name = _LIST_FOR_TYPE[device.type]
        for row in query_replayed(
            store,
            device.id,
            start,
            end,
            plant_timezone=plant_timezone,
            faults=faults,
        ):
            by_time[row.observed_at][list_name].append(
                ServedReading(device.id, row.observed_at, row.values, row.replayed)
            )

    chosen: list[datetime] = []
    count = 0
    ordered = sorted(by_time)
    for moment in ordered:
        size = sum(len(rows) for rows in by_time[moment].values())
        # A timestamp larger than the limit occupies a page by itself.
        if chosen and count + size > limit:
            break
        chosen.append(moment)
        count += size

    selected: dict[str, list[ServedReading]] = {name: [] for name in _LISTS}
    for moment in chosen:
        bucket = by_time[moment]
        for name in _LISTS:
            selected[name].extend(bucket.get(name, ()))
    next_from = ordered[len(chosen)] if len(chosen) < len(ordered) else None
    return ReadingsSlice(
        strings=selected["strings"],
        inverters=selected["inverters"],
        environment=selected["environment"],
        plant=selected["plant"],
        next_from=next_from,
    )
