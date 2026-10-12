"""Cell-key helpers for baseline profiles.

A cell is keyed by irradiance bucket, local hour, and calendar month.
Hour and month use the plant's IANA timezone. Storage stays UTC.
"""

import math
from datetime import datetime
from zoneinfo import ZoneInfo


def irradiance_bucket(irradiance: float, width: int) -> int:
    if width <= 0:
        raise ValueError("width must be positive")
    if irradiance < 0:
        return 0
    return math.floor(irradiance / width) * width


def local_hour(observed_at: datetime, tz: str) -> int:
    return _as_local(observed_at, tz).hour


def local_month(observed_at: datetime, tz: str) -> int:
    return _as_local(observed_at, tz).month


def _as_local(observed_at: datetime, tz: str) -> datetime:
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    return observed_at.astimezone(ZoneInfo(tz))
