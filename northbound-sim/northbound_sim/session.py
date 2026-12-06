"""API-account session, call limits, fault injection and the call log.

Behaviour follows the NBI reference as summarised in ADR-0008:
- login returns the token in the ``XSRF-TOKEN`` response header (also set as
  a cookie); the token lasts 30 minutes and each call extends it;
- one online session per account: a new login invalidates the old token;
- a data call without a valid token returns failCode 305;
- five wrong passwords in 10 minutes lock the account for 30 minutes (20400);
- section 4.2 call limits return failCode 407 when ``enforce_limits`` is on.
Wall-clock time (not the simulated clock) drives tokens and limits, as on the
real service.
"""

import secrets
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

Monotonic = Callable[[], float]

LOGIN = "/thirdData/login"
LOGOUT = "/thirdData/logout"
STATIONS = "/thirdData/stations"
DEV_LIST = "/thirdData/getDevList"
STATION_REAL = "/thirdData/getStationRealKpi"
DEV_REAL = "/thirdData/getDevRealKpi"
DEV_HISTORY = "/thirdData/getDevHistoryKpi"

_TEN_MINUTES = 600.0
_FIVE_MINUTES = 300.0
_ONE_DAY = 86400.0


def _roundup(n: int, d: int) -> int:
    return 0 if n <= 0 else (n + d - 1) // d


class SessionStore:
    def __init__(
        self,
        user_name: str,
        system_code: str,
        ttl_seconds: float,
        monotonic: Monotonic | None = None,
    ) -> None:
        self._user = user_name
        self._code = system_code
        self._ttl = ttl_seconds
        self._now = monotonic or time.monotonic
        self._lock = threading.Lock()
        self._token: str | None = None
        self._expires = 0.0
        self._failures: deque[float] = deque()
        self._locked_until = 0.0
        self.logins = 0

    def login(self, user_name: object, system_code: object) -> str | None:
        """Return a new token, or None on a wrong account or a lock (20400)."""
        with self._lock:
            now = self._now()
            if now < self._locked_until:
                return None
            ok = (
                isinstance(user_name, str)
                and isinstance(system_code, str)
                and secrets.compare_digest(user_name, self._user)
                and secrets.compare_digest(system_code, self._code)
            )
            if not ok:
                self._failures.append(now)
                while self._failures and self._failures[0] <= now - _TEN_MINUTES:
                    self._failures.popleft()
                if len(self._failures) >= 5:
                    self._locked_until = now + 1800
                    self._failures.clear()
                return None
            self._failures.clear()
            self._token = secrets.token_urlsafe(32)
            self._expires = now + self._ttl
            self.logins += 1
            return self._token

    def check(self, token: str | None) -> bool:
        """True and extend the session when ``token`` is the live token."""
        with self._lock:
            now = self._now()
            if (
                token
                and self._token
                and secrets.compare_digest(token, self._token)
                and now < self._expires
            ):
                self._expires = now + self._ttl
                return True
            return False

    def logout(self, token: str | None) -> bool:
        with self._lock:
            if token and self._token and secrets.compare_digest(token, self._token):
                self._token = None
                return True
            return False

    def expire(self) -> None:
        with self._lock:
            self._token = None


class _Window:
    def __init__(self, max_calls: int, seconds: float) -> None:
        self.max_calls = max_calls
        self.seconds = seconds
        self.stamps: deque[float] = deque()

    def take(self, now: float) -> bool:
        while self.stamps and self.stamps[0] <= now - self.seconds:
            self.stamps.popleft()
        if len(self.stamps) >= self.max_calls:
            return False
        self.stamps.append(now)
        return True


class CallLimits:
    """Section 4.2 budgets for one API account, from the served plant/device counts."""

    def __init__(
        self,
        plants: int,
        devices_by_type: dict[int, int],
        monotonic: Monotonic | None = None,
    ) -> None:
        self._now = monotonic or time.monotonic
        self._lock = threading.Lock()
        p100 = _roundup(plants, 100)
        self.budgets: dict[str, tuple[int, float]] = {
            LOGIN: (5, _TEN_MINUTES),
            LOGOUT: (5, _TEN_MINUTES),
            STATIONS: (p100 * 10 + 24, _ONE_DAY),
            DEV_LIST: (p100 + 24, _ONE_DAY),
            STATION_REAL: (p100, _FIVE_MINUTES),
            DEV_REAL: (sum(_roundup(n, 100) for n in devices_by_type.values()), _FIVE_MINUTES),
            DEV_HISTORY: (sum(_roundup(n, 10) for n in devices_by_type.values()) + 24, _ONE_DAY),
        }
        self._windows = {path: _Window(*spec) for path, spec in self.budgets.items()}

    def take(self, path: str) -> bool:
        window = self._windows.get(path)
        if window is None:
            return True
        with self._lock:
            return window.take(self._now())

    def usage(self) -> dict[str, dict[str, float]]:
        with self._lock:
            now = self._now()
            out: dict[str, dict[str, float]] = {}
            for path, window in self._windows.items():
                used = sum(1 for stamp in window.stamps if stamp > now - window.seconds)
                out[path] = {"used": used, "max": window.max_calls, "window_seconds": window.seconds}
            return out


@dataclass
class Fault:
    fail_code: int
    remaining: int
    path: str = "*"


class FaultStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._faults: list[Fault] = []

    def add(self, fault: Fault) -> None:
        with self._lock:
            self._faults.append(fault)

    def clear(self) -> None:
        with self._lock:
            self._faults.clear()

    def take(self, path: str) -> int | None:
        with self._lock:
            for fault in self._faults:
                if fault.remaining > 0 and fault.path in ("*", path):
                    fault.remaining -= 1
                    code = fault.fail_code
                    self._faults = [f for f in self._faults if f.remaining > 0]
                    return code
            return None

    def pending(self) -> list[dict[str, Any]]:
        with self._lock:
            return [vars(f).copy() for f in self._faults]


@dataclass
class CallLog:
    limit: int = 500
    entries: deque[dict[str, Any]] = field(default_factory=deque)
    counts: dict[str, dict[str, int]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def record(self, entry: dict[str, Any]) -> None:
        with self._lock:
            self.entries.append(entry)
            while len(self.entries) > self.limit:
                self.entries.popleft()
            per_path = self.counts.setdefault(entry["path"], {})
            key = str(entry["failCode"])
            per_path[key] = per_path.get(key, 0) + 1

    def snapshot(self, last: int = 100) -> dict[str, Any]:
        with self._lock:
            return {
                "counts": {path: dict(codes) for path, codes in self.counts.items()},
                "recent": list(self.entries)[-last:],
            }
