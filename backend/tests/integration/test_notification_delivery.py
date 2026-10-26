import smtplib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.events import ConfirmedAlertEvent, EventDispatcher
from app.models.application.alert import Alert
from app.models.application.notification import NotificationHistory
from app.repositories.configuration import ConfigurationRepository
from app.scheduler.jobs import run_notification_retry
from app.services.alerts.service import AlertService
from app.services.analysis.service import AnalysisService
from app.services.notifications.channel import (
    DeliveryResult,
    EmailChannel,
    NotificationMessage,
)
from app.services.notifications.service import NotificationService
from tests.conftest import AssetFactory
from tests.integration.test_analysis_service import (
    _currents,
    _cycle,
    _setup,
    _telemetry,
)
from tests.smtp_box import SmtpInbox, smtp_inbox

_PASSWORD = "smtp-secret-value"
_ONE = "one@example.com"
_TWO = "two@example.com"


class _Channel:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.messages: list[NotificationMessage] = []

    def send(self, message: NotificationMessage) -> DeliveryResult:
        self.messages.append(message)
        if self.fail:
            return DeliveryResult(ok=False, error="mailbox unavailable")
        return DeliveryResult(ok=True, error=None)


def _settings(**extra: object) -> Settings:
    values: dict[str, object] = {
        "source_adapter": "fake",
        "frontend_base_url": "http://localhost:5173",
    }
    values.update(extra)
    return Settings().model_copy(update=values)


def _configure(
    session: Session,
    recipients: list[str],
    *,
    min_severity: str = "low",
    notify_recovery: bool = False,
) -> None:
    repository = ConfigurationRepository(session)
    repository.upsert("notifications", "recipients", recipients)
    repository.upsert("notifications", "min_severity", min_severity)
    repository.upsert("notifications", "notify_recovery", notify_recovery)


def _analysis(
    session: Session,
    telemetry: Session,
    settings: Settings,
    channel: _Channel | EmailChannel,
) -> AnalysisService:
    dispatcher = EventDispatcher()
    alerts = AlertService(session)
    notifications = NotificationService(session, settings, channel)
    dispatcher.subscribe(ConfirmedAlertEvent, alerts.on_confirmed)
    dispatcher.subscribe(ConfirmedAlertEvent, notifications.on_confirmed)
    return AnalysisService(
        session, telemetry, settings, dispatcher, alerts
    )


def _rows(session: Session) -> list[NotificationHistory]:
    statement = select(NotificationHistory).order_by(
        NotificationHistory.recipient
    )
    return list(session.scalars(statement).all())


def _evaluate(
    service: AnalysisService,
    session: Session,
    telemetry: Session,
    fixture: object,
    currents: tuple[float, ...],
) -> None:
    for index, current in enumerate(currents):
        cycle_id = _cycle(session, index)
        _telemetry(
            telemetry,
            fixture,  # type: ignore[arg-type]
            index,
            _currents(fixture, current),  # type: ignore[arg-type]
        )
        service.evaluate_cycle(cycle_id)


def test_confirmed_alert_sends_one_email_per_recipient(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    _configure(application_session, [_ONE, _TWO])
    settings = _settings()
    with smtp_inbox(password=_PASSWORD) as inbox:
        channel = EmailChannel(
            host="127.0.0.1",
            port=inbox.port,
            username=inbox.username,
            password=inbox.password,
            sender="alerts@example.com",
            ssl_context=inbox.client_context(),
        )
        service = _analysis(
            application_session, telemetry_session, settings, channel
        )
        _evaluate(service, application_session, telemetry_session, fixture, (4.0, 4.0))

        rows = _rows(application_session)
        assert [row.recipient for row in rows] == [_ONE, _TWO]
        assert {row.status for row in rows} == {"sent"}
        assert {row.attempts for row in rows} == {1}
        assert len({row.alert_id for row in rows}) == 1
        _assert_inbox(inbox, rows[0].alert_id, fixture.strings[0].code)


def test_flag_produces_no_mail(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    _configure(application_session, [_ONE])
    channel = _Channel()
    service = _analysis(
        application_session, telemetry_session, _settings(), channel
    )

    _evaluate(service, application_session, telemetry_session, fixture, (4.0,))

    assert channel.messages == []
    assert _rows(application_session) == []


def test_alerts_disabled_produces_no_mail(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    _configure(application_session, [_ONE])
    channel = _Channel()
    service = _analysis(
        application_session,
        telemetry_session,
        _settings(alerts_enabled=False),
        channel,
    )

    _evaluate(
        service, application_session, telemetry_session, fixture, (4.0, 4.0)
    )

    assert channel.messages == []
    assert _rows(application_session) == []
    assert application_session.scalars(select(Alert)).all() == []


def test_refresh_and_recovery_produce_no_extra_mail(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    _configure(application_session, [_ONE], notify_recovery=True)
    channel = _Channel()
    service = _analysis(
        application_session, telemetry_session, _settings(), channel
    )

    _evaluate(
        service,
        application_session,
        telemetry_session,
        fixture,
        (4.0, 4.0, 3.0, 8.0),
    )

    assert len(channel.messages) == 1
    assert "medium" in channel.messages[0].subject
    rows = _rows(application_session)
    assert len(rows) == 1
    assert rows[0].status == "sent"
    alert = application_session.scalars(select(Alert)).one()
    assert alert.severity == "high"
    assert alert.recovered_at is not None


def test_severity_below_the_minimum_produces_no_mail(
    application_session: Session,
    telemetry_session: Session,
    asset_factory: AssetFactory,
) -> None:
    fixture = _setup(application_session, asset_factory)
    _configure(application_session, [_ONE], min_severity="high")
    channel = _Channel()
    service = _analysis(
        application_session, telemetry_session, _settings(), channel
    )

    _evaluate(
        service, application_session, telemetry_session, fixture, (4.0, 4.0)
    )

    assert channel.messages == []
    assert _rows(application_session) == []
    assert application_session.scalars(select(Alert)).one().severity == "medium"


def test_failed_delivery_stays_pending_without_the_password(
    application_session: Session,
    asset_factory: AssetFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alert = _open_alert(application_session, asset_factory)
    _configure(application_session, [_ONE])

    class _Boom:
        def __init__(self, *args: object, **kwargs: object) -> None:
            del args, kwargs

        def __enter__(self) -> "_Boom":
            raise smtplib.SMTPException(f"auth failed for {_PASSWORD}")

        def __exit__(self, *args: object) -> bool:
            return False

    monkeypatch.setattr(smtplib, "SMTP", _Boom)
    channel = EmailChannel(
        host="127.0.0.1",
        port=2525,
        username="mailer",
        password=_PASSWORD,
        sender="alerts@example.com",
    )
    NotificationService(application_session, _settings(), channel).on_confirmed(
        _event(alert)
    )

    row = _rows(application_session)[0]
    assert row.status == "pending"
    assert row.attempts == 1
    assert row.last_error is not None
    assert _PASSWORD not in row.last_error


def test_retry_job_marks_the_row_failed_after_five_attempts(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    alert = _open_alert(application_session, asset_factory)
    _configure(application_session, [_ONE])
    failing = _Channel(fail=True)
    NotificationService(application_session, _settings(), failing).on_confirmed(
        _event(alert)
    )
    application_session.commit()
    settings = _settings()

    for attempts in (2, 3, 4):
        run_notification_retry(settings, failing)
        application_session.expire_all()
        row = _rows(application_session)[0]
        assert (row.status, row.attempts) == ("pending", attempts)

    run_notification_retry(settings, failing)
    application_session.expire_all()
    row = _rows(application_session)[0]
    assert (row.status, row.attempts) == ("failed", 5)
    assert len(failing.messages) == 5


def test_retry_job_sends_a_pending_row(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    alert = _open_alert(application_session, asset_factory)
    _configure(application_session, [_ONE])
    NotificationService(
        application_session, _settings(), _Channel(fail=True)
    ).on_confirmed(_event(alert))
    application_session.commit()
    succeeding = _Channel()

    run_notification_retry(_settings(), succeeding)

    application_session.expire_all()
    row = _rows(application_session)[0]
    assert (row.status, row.attempts) == ("sent", 2)
    assert succeeding.messages[0].recipient == _ONE
    assert alert.fingerprint in succeeding.messages[0].text_body


def _open_alert(session: Session, asset_factory: AssetFactory) -> Alert:
    solar_string = asset_factory.string()
    when = datetime(2026, 10, 27, 2, 0, tzinfo=UTC)
    alert = Alert(
        string_id=solar_string.id,
        fingerprint="low_current",
        status="open",
        severity="medium",
        first_detected_at=when,
        confirmed_at=when + timedelta(minutes=10),
        last_seen_at=when + timedelta(minutes=10),
    )
    session.add(alert)
    session.flush()
    return alert


def _event(alert: Alert) -> ConfirmedAlertEvent:
    return ConfirmedAlertEvent(
        string_id=alert.string_id,
        fingerprint=alert.fingerprint,
        severity=alert.severity,
        cycle_id=uuid.uuid4(),
        first_detected_at=alert.first_detected_at,
        confirmed_at=alert.confirmed_at,
    )


def _assert_inbox(inbox: SmtpInbox, alert_id: uuid.UUID, string_code: str) -> None:
    assert inbox.tls_used == [True, True]
    messages = inbox.messages()
    assert len(messages) == 2
    assert {message["To"] for message in messages} == {_ONE, _TWO}
    for message in messages:
        assert message["From"] == "alerts@example.com"
        assert message["Subject"] == f"SolarAIM medium alert on {string_code}"
        text = str(message.get_body(preferencelist=("plain",)).get_content())
        html = str(message.get_body(preferencelist=("html",)).get_content())
        assert "Vallibel Dolahena - Plant 1" in text
        assert "mdb1-inverter-01" in text
        assert string_code in text
        assert "low_current" in text
        assert "medium" in text
        assert f"http://localhost:5173/alerts/{alert_id}" in text
        assert f'href="http://localhost:5173/alerts/{alert_id}"' in html
        raw = str(message)
        assert _PASSWORD not in raw
