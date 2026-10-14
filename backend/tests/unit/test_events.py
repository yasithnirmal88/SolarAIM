import uuid
from datetime import UTC, datetime

import pytest

from app.core.events import ConfirmedAlertEvent, EventDispatcher


def _event() -> ConfirmedAlertEvent:
    return ConfirmedAlertEvent(
        string_id=uuid.uuid4(),
        fingerprint="low_current",
        severity="medium",
        cycle_id=uuid.uuid4(),
        first_detected_at=datetime(2026, 9, 28, 5, 35, tzinfo=UTC),
        confirmed_at=datetime(2026, 9, 28, 5, 45, tzinfo=UTC),
    )


def test_handlers_run_in_subscription_order() -> None:
    order: list[str] = []
    dispatcher = EventDispatcher()
    dispatcher.subscribe(ConfirmedAlertEvent, lambda _event: order.append("first"))
    dispatcher.subscribe(ConfirmedAlertEvent, lambda _event: order.append("second"))

    dispatcher.publish(_event())

    assert order == ["first", "second"]


def test_handler_exception_propagates_and_later_handlers_do_not_run() -> None:
    order: list[str] = []
    dispatcher = EventDispatcher()

    def fail(_event: ConfirmedAlertEvent) -> None:
        order.append("fail")
        raise RuntimeError("handler failed")

    dispatcher.subscribe(ConfirmedAlertEvent, fail)
    dispatcher.subscribe(ConfirmedAlertEvent, lambda _event: order.append("later"))

    with pytest.raises(RuntimeError, match="handler failed"):
        dispatcher.publish(_event())

    assert order == ["fail"]
