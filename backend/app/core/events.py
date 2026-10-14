"""Typed in-process events. There is no global dispatcher."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class ConfirmedAlertEvent:
    string_id: uuid.UUID
    fingerprint: str
    severity: str
    cycle_id: uuid.UUID
    first_detected_at: datetime
    confirmed_at: datetime


class EventDispatcher:
    """Run handlers for one event synchronously, in subscription order.

    An exception from a handler propagates and later handlers do not run.
    """

    def __init__(self) -> None:
        self._handlers: dict[type[object], list[Callable[[Any], None]]] = {}

    def subscribe(
        self, event_type: type[object], handler: Callable[[Any], None]
    ) -> None:
        self._handlers.setdefault(event_type, []).append(handler)

    def publish(self, event: object) -> None:
        for handler in tuple(self._handlers.get(type(event), ())):
            handler(event)
