"""In-memory faults and cloud events. They never modify stored series."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import uuid4


class FaultKind(StrEnum):
    MULTIPLIER = "multiplier"
    DISCONNECT = "disconnect"


class EffectKind(StrEnum):
    MULTIPLIER = "multiplier"
    DISCONNECT = "disconnect"
    CLOUD = "cloud"


@dataclass(frozen=True)
class Fault:
    id: str
    string_id: str
    kind: FaultKind
    factor: float
    start: datetime
    end: datetime


@dataclass(frozen=True)
class CloudEvent:
    id: str
    string_ids: tuple[str, ...]
    factor: float
    start: datetime
    end: datetime


@dataclass(frozen=True)
class ActiveEffect:
    kind: EffectKind
    factor: float


class FaultStore:
    """Faults and cloud events keyed by the mock string id (source_asset_id)."""

    def __init__(self) -> None:
        self._faults: dict[str, Fault] = {}
        self._clouds: dict[str, CloudEvent] = {}

    def add_fault(
        self,
        string_id: str,
        kind: FaultKind | str,
        *,
        factor: float,
        start: datetime,
        end: datetime,
    ) -> Fault:
        """Record a fault on [start, end). Disconnect ignores factor when applied."""
        _require_window(start, end)
        fault = Fault(
            id=str(uuid4()),
            string_id=string_id,
            kind=FaultKind(kind),
            factor=float(factor),
            start=start,
            end=end,
        )
        self._faults[fault.id] = fault
        return fault

    def remove_fault(self, fault_id: str) -> None:
        del self._faults[fault_id]

    def list_faults(self) -> tuple[Fault, ...]:
        return tuple(self._faults.values())

    def list_clouds(self) -> tuple[CloudEvent, ...]:
        return tuple(self._clouds.values())

    def add_cloud(
        self,
        string_ids: Sequence[str],
        *,
        factor: float,
        start: datetime,
        end: datetime,
    ) -> CloudEvent:
        """Record a cloud event on [start, end) for the listed string ids."""
        _require_window(start, end)
        event = CloudEvent(
            id=str(uuid4()),
            string_ids=_string_ids(string_ids),
            factor=float(factor),
            start=start,
            end=end,
        )
        self._clouds[event.id] = event
        return event

    def effects_at(
        self, string_id: str, observed_at: datetime
    ) -> tuple[ActiveEffect, ...]:
        """Effects whose [start, end) window contains this served timestamp."""
        active: list[ActiveEffect] = []
        for fault in self._faults.values():
            if fault.string_id == string_id and _in_window(fault, observed_at):
                active.append(ActiveEffect(EffectKind(fault.kind), fault.factor))
        for event in self._clouds.values():
            if string_id in event.string_ids and _in_window(event, observed_at):
                active.append(ActiveEffect(EffectKind.CLOUD, event.factor))
        return tuple(active)


def _require_window(start: datetime, end: datetime) -> None:
    if start >= end:
        raise ValueError("window must satisfy from < until")


def _in_window(effect: Fault | CloudEvent, observed_at: datetime) -> bool:
    return effect.start <= observed_at < effect.end


def _string_ids(string_ids: Sequence[str]) -> tuple[str, ...]:
    if isinstance(string_ids, str) or not string_ids:
        raise ValueError("cloud event needs one or more string ids")
    seen: set[str] = set()
    unique: list[str] = []
    for string_id in string_ids:
        if string_id in seen:
            continue
        seen.add(string_id)
        unique.append(string_id)
    return tuple(unique)
