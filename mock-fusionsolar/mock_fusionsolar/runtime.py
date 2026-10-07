"""In-memory process state. Reload replaces reports and leaves clock and faults."""

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from mock_fusionsolar.loader.xlsx import LoadedReport, load_reports
from mock_fusionsolar.model.catalog import Catalog, build_catalog
from mock_fusionsolar.model.series import TimeSeriesStore, build_store
from mock_fusionsolar.replay.clock import SimulatedClock, WallClock
from mock_fusionsolar.replay.faults import FaultStore
from mock_fusionsolar.settings import Settings


class Runtime:
    def __init__(
        self, settings: Settings, wall_clock: WallClock | None = None
    ) -> None:
        self.settings = settings
        self.wall_clock = wall_clock
        self.faults = FaultStore()
        self.clock: SimulatedClock | None = None
        self.catalog: Catalog
        self.store: TimeSeriesStore
        self.covered_dates: list[date]
        self.loaded_files: int
        self.row_counts: dict[str, int]
        self.reload_reports()

    def reload_reports(self) -> None:
        """Re-read REPORTS_DIR. An existing clock and the fault store stay."""
        reports = _load_reports(self.settings)
        catalog = build_catalog(
            reports,
            self.settings.plant_timezone,
            self.settings.unmonitored_hint_max_current_a,
        )
        store = build_store(reports)
        covered = _covered_dates(reports)
        clock = self.clock
        if clock is None:
            clock = _make_clock(self.settings, covered, self.wall_clock)
        self.catalog = catalog
        self.store = store
        self.covered_dates = covered
        self.loaded_files = len(reports)
        self.row_counts = _row_counts(reports)
        self.clock = clock

    def replay_end(self) -> datetime | None:
        """Exclusive end of the last covered local day."""
        if not self.covered_dates:
            return None
        following = self.covered_dates[-1] + timedelta(days=1)
        zone = ZoneInfo(self.settings.plant_timezone)
        return datetime(following.year, following.month, following.day, tzinfo=zone)


def _load_reports(settings: Settings) -> list[LoadedReport]:
    if not settings.reports_dir.is_dir():
        return []
    return load_reports(settings.reports_dir, settings.plant_timezone)


def _covered_dates(reports: Sequence[LoadedReport]) -> list[date]:
    return sorted({day for report in reports for day in report.covered_dates})


def _row_counts(reports: Sequence[LoadedReport]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for report in reports:
        key = report.report_type.value
        counts[key] = counts.get(key, 0) + len(report.rows)
    return counts


def _make_clock(
    settings: Settings,
    covered: Sequence[date],
    wall_clock: WallClock | None,
) -> SimulatedClock | None:
    if not covered and settings.replay_start is None:
        return None
    return SimulatedClock(
        plant_timezone=settings.plant_timezone,
        covered_dates=covered,
        replay_start=settings.replay_start,
        speed=settings.default_clock_speed,
        wall_clock=wall_clock,
    )
