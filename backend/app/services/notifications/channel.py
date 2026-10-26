"""Delivery channels. Email is the only channel this phase sends."""

import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

logger = logging.getLogger(__name__)

_ERROR_LIMIT = 500


@dataclass(frozen=True)
class NotificationMessage:
    recipient: str
    subject: str
    text_body: str
    html_body: str


@dataclass(frozen=True)
class DeliveryResult:
    ok: bool
    error: str | None = None


class NotificationChannel(Protocol):
    def send(self, message: NotificationMessage) -> DeliveryResult: ...


class EmailChannel:
    """SMTP submission with STARTTLS. Credentials are never logged."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str,
        password: str,
        sender: str,
        ssl_context: ssl.SSLContext | None = None,
        timeout: float = 10,
    ) -> None:
        self._host = host.strip()
        self._port = port
        self._username = username.strip()
        self._password = password
        self._sender = sender.strip()
        self._ssl_context = ssl_context
        self._timeout = timeout

    def send(self, message: NotificationMessage) -> DeliveryResult:
        if self._host == "":
            return DeliveryResult(ok=False, error="smtp host is not configured")
        if self._sender == "":
            return DeliveryResult(
                ok=False, error="smtp from address is not configured"
            )
        email = _email(self._sender, message)
        try:
            with smtplib.SMTP(
                self._host, self._port, timeout=self._timeout
            ) as smtp:
                smtp.ehlo()
                smtp.starttls(context=self._ssl_context)
                smtp.ehlo()
                if self._username != "":
                    smtp.login(self._username, self._password)
                smtp.send_message(email)
        except Exception as error:
            detail = self._sanitise(str(error)) or type(error).__name__
            logger.warning(
                "email delivery failed error=%s detail=%s",
                type(error).__name__,
                detail,
            )
            return DeliveryResult(ok=False, error=detail)
        return DeliveryResult(ok=True, error=None)

    def _sanitise(self, text: str) -> str:
        cleaned = text.replace("\x00", "")
        for secret in (self._password, self._username):
            if secret:
                cleaned = cleaned.replace(secret, "***")
        if len(cleaned) > _ERROR_LIMIT:
            return cleaned[:_ERROR_LIMIT]
        return cleaned


def _email(sender: str, message: NotificationMessage) -> EmailMessage:
    email = EmailMessage()
    email["From"] = _header(sender)
    email["To"] = _header(message.recipient)
    email["Subject"] = _header(message.subject)
    email.set_content(message.text_body)
    email.add_alternative(message.html_body, subtype="html")
    return email


def _header(value: str) -> str:
    return value.replace("\r", " ").replace("\n", " ")
