"""Pure confirmation transitions for one fingerprint row. No I/O."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

CONFIRMATION_CYCLES = 2

ConfirmationState = Literal["none", "potential", "confirmed"]
Effect = Literal["flagged", "confirmed", "refreshed", "recovered", "reset"]
CycleOutcome = Literal["normal", "abnormal", "ineligible"]


@dataclass(frozen=True)
class StateSnapshot:
    state: ConfirmationState
    consecutive_count: int
    first_abnormal_cycle_id: uuid.UUID | None = None
    last_abnormal_cycle_id: uuid.UUID | None = None
    last_abnormal_window_start: datetime | None = None


def transition(
    snapshot: StateSnapshot,
    outcome: CycleOutcome,
    fingerprint_of_this_evaluation: str | None,
    row_fingerprint: str,
    cycle_id: uuid.UUID,
    window_start: datetime,
    interval: timedelta,
) -> tuple[StateSnapshot, tuple[Effect, ...]]:
    """Apply one cycle to one confirmation row.

    Consecutive means ``last_abnormal_window_start`` equals
    ``window_start - interval``. Effects are ``flagged``, ``confirmed``,
    ``refreshed``, ``recovered``, or ``reset``.
    """
    _require_aware(window_start, "window_start")
    if outcome not in ("normal", "abnormal", "ineligible"):
        raise ValueError(f"unknown outcome: {outcome!r}")

    same = (
        outcome == "abnormal" and fingerprint_of_this_evaluation == row_fingerprint
    )
    consecutive = _is_consecutive(snapshot, window_start, interval)

    if snapshot.state == "none":
        if same:
            return _flag(cycle_id, window_start), ("flagged",)
        return snapshot, ()

    if snapshot.state == "potential":
        if same and consecutive:
            return _confirm(snapshot, cycle_id, window_start), ("confirmed",)
        if same:
            return _flag(cycle_id, window_start), ("flagged",)
        return _clear(), ("reset",)

    if snapshot.state == "confirmed":
        if same and consecutive:
            return _refresh(snapshot, cycle_id, window_start), ("refreshed",)
        if same:
            return _flag(cycle_id, window_start), ("flagged",)
        if outcome == "normal":
            return _clear(), ("recovered",)
        return snapshot, ()

    raise ValueError(f"unknown state: {snapshot.state!r}")


def _is_consecutive(
    snapshot: StateSnapshot, window_start: datetime, interval: timedelta
) -> bool:
    previous = snapshot.last_abnormal_window_start
    if previous is None:
        return False
    return previous == window_start - interval


def _flag(cycle_id: uuid.UUID, window_start: datetime) -> StateSnapshot:
    return StateSnapshot(
        state="potential",
        consecutive_count=1,
        first_abnormal_cycle_id=cycle_id,
        last_abnormal_cycle_id=cycle_id,
        last_abnormal_window_start=window_start,
    )


def _confirm(
    snapshot: StateSnapshot, cycle_id: uuid.UUID, window_start: datetime
) -> StateSnapshot:
    return StateSnapshot(
        state="confirmed",
        consecutive_count=CONFIRMATION_CYCLES,
        first_abnormal_cycle_id=snapshot.first_abnormal_cycle_id,
        last_abnormal_cycle_id=cycle_id,
        last_abnormal_window_start=window_start,
    )


def _refresh(
    snapshot: StateSnapshot, cycle_id: uuid.UUID, window_start: datetime
) -> StateSnapshot:
    return StateSnapshot(
        state="confirmed",
        consecutive_count=snapshot.consecutive_count + 1,
        first_abnormal_cycle_id=snapshot.first_abnormal_cycle_id,
        last_abnormal_cycle_id=cycle_id,
        last_abnormal_window_start=window_start,
    )


def _clear() -> StateSnapshot:
    return StateSnapshot(state="none", consecutive_count=0)


def _require_aware(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise ValueError(f"{name} must be timezone-aware")
