from email.message import EmailMessage

from app.services.notifications.channel import EmailChannel
from app.services.notifications.templates import render_test_message
from tests.smtp_box import smtp_inbox

_PASSWORD = "smtp-secret-value"


def _text(message: EmailMessage) -> str:
    body = message.get_body(preferencelist=("plain",))
    assert body is not None
    return str(body.get_content())


def _html(message: EmailMessage) -> str:
    body = message.get_body(preferencelist=("html",))
    assert body is not None
    return str(body.get_content())


def test_email_channel_uses_starttls_and_hides_credentials() -> None:
    with smtp_inbox(password=_PASSWORD) as inbox:
        channel = EmailChannel(
            host="127.0.0.1",
            port=inbox.port,
            username=inbox.username,
            password=inbox.password,
            sender="alerts@example.com",
            ssl_context=inbox.client_context(),
        )
        result = channel.send(render_test_message("ops@example.com"))

        assert result == result.__class__(ok=True, error=None)
        assert inbox.tls_used == [True]
        assert len(inbox.raw_messages) == 1
        raw = inbox.raw_messages[0].decode()
        assert _PASSWORD not in raw
        assert inbox.username not in raw
        message = inbox.messages()[0]
        assert message["From"] == "alerts@example.com"
        assert message["To"] == "ops@example.com"
        assert message["Subject"] == "SolarAIM test notification"
        assert "No alert is attached." in _text(message)
        assert "No alert is attached." in _html(message)
