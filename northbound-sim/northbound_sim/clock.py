"""Simulated management-system clock. ``params.currentTime`` reads it."""

import threading
from collections.abc import Callable
from datetime import UTC, datetime

WallClock = Callable[[], datetime]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SimClock:
    def __init__(
        self, start: datetime, speed: float = 1.0, wall_clock: WallClock | None = None
    ) -> None:
        if start.tzinfo is None:
            raise ValueError("clock start must be timezone-aware")
        self._wall = wall_clock or _utc_now
        self._lock = threading.Lock()
        self._anchor = start.astimezone(UTC)
        self._wall_anchor = self._wall()
        self._speed = speed

    @property
    def speed(self) -> float:
        return self._speed

    def now(self) -> datetime:
        with self._lock:
            return self._anchor + (self._wall() - self._wall_anchor) * self._speed

    def now_ms(self) -> int:
        return int(self.now().timestamp() * 1000)

    def set(self, at: datetime | None = None, speed: float | None = None) -> None:
        with self._lock:
            wall = self._wall()
            current = self._anchor + (wall - self._wall_anchor) * self._speed
            if at is not None:
                if at.tzinfo is None:
                    raise ValueError("clock time must be timezone-aware")
                current = at.astimezone(UTC)
            self._anchor = current
            self._wall_anchor = wall
            if speed is not None:
                if speed < 0:
                    raise ValueError("speed must be >= 0")
                self._speed = speed
