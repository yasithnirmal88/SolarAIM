"""Source-time cycle windows.

A window is half-open ``[window_start, window_end)`` in UTC. ``window_end`` is
``source_now`` floored to ``CYCLE_INTERVAL_MINUTES``, and ``window_start`` is
one interval earlier. Wall-clock time is never used: the mock's data lives on
the simulated clock.
"""

from datetime import UTC, datetime, timedelta

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def floor_to_interval(moment: datetime, interval_minutes: int) -> datetime:
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("moment must be timezone-aware")
    if interval_minutes < 1:
        raise ValueError("interval_minutes must be positive")
    moment = moment.astimezone(UTC)
    interval = timedelta(minutes=interval_minutes)
    elapsed = moment - _EPOCH
    return _EPOCH + (elapsed - (elapsed % interval))


def due_window_starts(
    source_time: datetime,
    interval_minutes: int,
    latest_window_end: datetime | None,
) -> list[datetime]:
    """Completed windows to run, oldest first.

    With no earlier cycle, that is only the latest completed window. Otherwise
    every window from ``latest_window_end`` up to, but not including, the
    current source boundary, so a fast simulated clock does not skip any.
    """
    completed_end = floor_to_interval(source_time, interval_minutes)
    interval = timedelta(minutes=interval_minutes)
    if latest_window_end is None:
        return [completed_end - interval]
    if latest_window_end.tzinfo is None or latest_window_end.utcoffset() is None:
        raise ValueError("latest_window_end must be timezone-aware")
    cursor = latest_window_end.astimezone(UTC)
    starts: list[datetime] = []
    while cursor < completed_end:
        starts.append(cursor)
        cursor += interval
    return starts
