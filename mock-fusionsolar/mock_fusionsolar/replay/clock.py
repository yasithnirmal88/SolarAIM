"""In-memory simulated clock. Tests pass a wall-clock callable and never sleep."""

from collections.abc import Callable, Sequence
from datetime import date, datetime, timezone
from typing import cast, get_args
from zoneinfo import ZoneInfo

from mock_fusionsolar.settings import ClockSpeed

WallClock = Callable[[], datetime]
_SPEEDS: frozenset[int] = frozenset(get_args(ClockSpeed))


class SimulatedClock:
    def __init__(
        self,
        *,
        plant_timezone: str,
        covered_dates: Sequence[date] = (),
        replay_start: datetime | None = None,
        speed: int = 1,
        wall_clock: WallClock | None = None,
    ) -> None:
        self._zone = ZoneInfo(plant_timezone)
        self._speed = _require_speed(speed)
        self._wall_clock = _utc_now if wall_clock is None else wall_clock
        self._replay_start = _initial_anchor(replay_start, covered_dates, self._zone)
        self._replay_anchor = self._replay_start
        self._wall_anchor = self._wall_clock()

    @property
    def speed(self) -> ClockSpeed:
        return self._speed

    @property
    def paused(self) -> bool:
        return self._speed == 0

    @property
    def replay_start(self) -> datetime:
        """Where the replay began. Speed changes and jumps do not move it."""
        return self._replay_start

    def now(self) -> datetime:
        return self._at(self._wall_clock())

    def set_speed(self, speed: int) -> None:
        """Re-anchor so simulated time does not jump when the speed changes."""
        checked = _require_speed(speed)
        wall_now = self._wall_clock()
        self._replay_anchor = self._at(wall_now)
        self._wall_anchor = wall_now
        self._speed = checked

    def jump_to(self, moment: datetime) -> None:
        """Set simulated now to this instant and keep the current speed."""
        self._replay_anchor = _in_zone(moment, self._zone)
        self._wall_anchor = self._wall_clock()

    def _at(self, wall_now: datetime) -> datetime:
        elapsed = wall_now - self._wall_anchor
        return self._replay_anchor + elapsed * self._speed


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _require_speed(speed: int) -> ClockSpeed:
    if speed not in _SPEEDS:
        allowed = ", ".join(str(item) for item in sorted(_SPEEDS))
        raise ValueError(f"clock speed must be one of {allowed}")
    return cast(ClockSpeed, speed)


def _initial_anchor(
    replay_start: datetime | None,
    covered_dates: Sequence[date],
    zone: ZoneInfo,
) -> datetime:
    if replay_start is not None:
        return _in_zone(replay_start, zone)
    if not covered_dates:
        raise ValueError("replay start is unset and no covered local day is loaded")
    first = min(covered_dates)
    return datetime(first.year, first.month, first.day, tzinfo=zone)


def _in_zone(moment: datetime, zone: ZoneInfo) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=zone)
    return moment.astimezone(zone)
