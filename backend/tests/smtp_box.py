"""Local SMTP inbox for notification tests. It does not relay."""

import socket
import ssl
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path

from aiosmtpd.controller import Controller
from aiosmtpd.smtp import AuthResult, LoginPassword

_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "smtp"
_CERT = _FIXTURE / "cert.pem"
_KEY = _FIXTURE / "key.pem"


@dataclass
class SmtpInbox:
    port: int
    username: str
    password: str
    raw_messages: list[bytes] = field(default_factory=list)
    tls_used: list[bool] = field(default_factory=list)

    def messages(self) -> list[EmailMessage]:
        parser = BytesParser(policy=policy.default)
        return [parser.parsebytes(raw) for raw in self.raw_messages]

    def client_context(self) -> ssl.SSLContext:
        return ssl.create_default_context(cafile=str(_CERT))


class _Capture:
    def __init__(self, inbox: SmtpInbox) -> None:
        self._inbox = inbox

    async def handle_DATA(self, server, session, envelope) -> str:
        del server
        raw = envelope.original_content
        if not isinstance(raw, bytes):
            raw = bytes(envelope.content)
        self._inbox.raw_messages.append(raw)
        self._inbox.tls_used.append(session.ssl is not None)
        return "250 Message accepted"


def _authenticator(username: str, password: str):
    def authenticate(server, session, envelope, mechanism, auth_data) -> AuthResult:
        del server, session, envelope, mechanism
        if not isinstance(auth_data, LoginPassword):
            return AuthResult(success=False, handled=False)
        login_ok = auth_data.login == username.encode()
        password_ok = auth_data.password == password.encode()
        if login_ok and password_ok:
            return AuthResult(success=True)
        return AuthResult(success=False, handled=False)

    return authenticate


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _server_context() -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(_CERT), str(_KEY))
    return context


@contextmanager
def smtp_inbox(
    *,
    username: str = "mailer",
    password: str = "smtp-secret-value",
) -> Iterator[SmtpInbox]:
    inbox = SmtpInbox(port=_free_port(), username=username, password=password)
    controller = Controller(
        _Capture(inbox),
        hostname="127.0.0.1",
        port=inbox.port,
        ready_timeout=30,
        tls_context=_server_context(),
        require_starttls=True,
        authenticator=_authenticator(username, password),
        auth_required=True,
        auth_require_tls=True,
    )
    controller.start()
    try:
        yield inbox
    finally:
        controller.stop()
