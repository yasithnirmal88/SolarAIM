"""In-process Northbound call limits from ADR-0008 section 4.2."""

import threading
from collections.abc import Callable

_LOGIN_PATH = "/thirdData/login"
_LOGOUT_PATH = "/thirdData/logout"
_PLANT_LIST_PATH = "/thirdData/stations"
_DEVICE_LIST_PATH = "/thirdData/getDevList"
_STATION_REAL_KPI_PATH = "/thirdData/getStationRealKpi"
_DEV_REAL_KPI_PATH = "/thirdData/getDevRealKpi"
_DEV_HISTORY_KPI_PATH = "/thirdData/getDevHistoryKpi"

_TEN_MINUTES = 600.0
_FIVE_MINUTES = 300.0
_ONE_DAY = 86400.0


def _roundup(numerator: int, denominator: int) -> int:
    if numerator <= 0:
        return 0
    return (numerator + denominator - 1) // denominator


class SlidingWindowLimiter:
    """Block until a call fits inside max_calls for window_seconds."""

    def __init__(self, max_calls: int, window_seconds: float) -> None:
        if max_calls < 0:
            raise ValueError("max_calls must be non-negative")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self._timestamps: list[float] = []
        self._lock = threading.Lock()

    def acquire(
        self,
        now: Callable[[], float],
        sleep: Callable[[float], None],
    ) -> None:
        if self.max_calls == 0:
            raise RuntimeError("call limit budget is zero")
        with self._lock:
            while True:
                current = now()
                cutoff = current - self.window_seconds
                self._timestamps = [stamp for stamp in self._timestamps if stamp > cutoff]
                if len(self._timestamps) < self.max_calls:
                    self._timestamps.append(current)
                    return
                wait = self._timestamps[0] + self.window_seconds - current
                if wait > 0:
                    sleep(wait)


class NorthboundCallLimiter:
    """Section 4.2 limits for the paths this adapter calls."""

    def __init__(
        self,
        *,
        plant_count: int = 1,
        login_max_calls: int = 5,
        login_window_seconds: float = _TEN_MINUTES,
    ) -> None:
        self._plant_count = max(plant_count, 0)
        self._devices_by_type: dict[int, int] = {}
        self._state_lock = threading.Lock()
        self._login = SlidingWindowLimiter(login_max_calls, login_window_seconds)
        self._logout = SlidingWindowLimiter(login_max_calls, login_window_seconds)
        self._data_buckets: dict[str, SlidingWindowLimiter] = {}

    def set_plant_count(self, count: int) -> None:
        with self._state_lock:
            self._plant_count = max(count, 0)

    def set_device_count(self, dev_type_id: int, count: int) -> None:
        with self._state_lock:
            self._devices_by_type[dev_type_id] = max(count, 0)

    def acquire(
        self,
        path: str,
        *,
        now: Callable[[], float],
        sleep: Callable[[float], None],
    ) -> None:
        if path in {_LOGIN_PATH, _LOGOUT_PATH}:
            bucket = self._login if path == _LOGIN_PATH else self._logout
            bucket.acquire(now, sleep)
            return

        key, max_calls, window = self._bucket_spec(path)
        if max_calls <= 0:
            return
        bucket = self._data_bucket(key, max_calls, window)
        bucket.acquire(now, sleep)

    def _data_bucket(
        self, key: str, max_calls: int, window_seconds: float
    ) -> SlidingWindowLimiter:
        with self._state_lock:
            bucket = self._data_buckets.get(key)
            if (
                bucket is None
                or bucket.max_calls != max_calls
                or bucket.window_seconds != window_seconds
            ):
                # A new budget starts a new window. The same budget keeps
                # the calls already counted.
                bucket = SlidingWindowLimiter(max_calls, window_seconds)
                self._data_buckets[key] = bucket
            return bucket

    def _bucket_spec(self, path: str) -> tuple[str, int, float]:
        with self._state_lock:
            plants = self._plant_count
            devices = dict(self._devices_by_type)

        if path == _PLANT_LIST_PATH:
            return "plant_list", _roundup(plants, 100) * 10 + 24, _ONE_DAY
        if path == _DEVICE_LIST_PATH:
            return "device_list", _roundup(plants, 100) + 24, _ONE_DAY
        if path == _STATION_REAL_KPI_PATH:
            return "station_real", _roundup(plants, 100), _FIVE_MINUTES
        if path == _DEV_REAL_KPI_PATH:
            per_type = sum(_roundup(count, 100) for count in devices.values())
            return "dev_real", per_type, _FIVE_MINUTES
        if path == _DEV_HISTORY_KPI_PATH:
            per_type = sum(_roundup(count, 10) for count in devices.values())
            return "dev_history", per_type + 24, _ONE_DAY
        return "unknown", 0, _ONE_DAY
