"""FusionSolar Northbound client for the API-account token.

Login and reuse follow ADR-0008. ``post_json`` attaches the token to a data
call. Payload mapping, the failCode table, and call limits are later tasks.
Do not log a token, password, ``Authorization`` header, or raw credential.
"""

import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.core.config import Settings
from app.sources.base import SourceContractError, SourceUnavailableError
from app.sources.dto import SourceAsset, SourceBatch, SourceHealth

# Section 3.2.2.1: the token is valid for 30 minutes. Section 7.1: a call
# within that window extends it. This mode has no refresh token.
_TOKEN_TTL = timedelta(minutes=30)
_TOKEN_HEADER = "XSRF-TOKEN"
_JSON = "application/json"
_ACCEPT = "application/json, */*"
# Section 6.1: not online. Login once and retry the data call.
_NOT_ONLINE = 305
_NOT_MAPPED = "northbound DTO mapping is not implemented"


def _origin(base_url: str) -> str:
    parts = urlsplit(base_url.strip())
    if parts.scheme not in {"http", "https"} or parts.hostname is None:
        raise SourceContractError("northbound base URL must be an http(s) origin")
    if parts.username is not None or parts.password is not None:
        raise SourceContractError("northbound base URL must not contain credentials")
    if parts.query or parts.fragment or parts.path not in {"", "/"}:
        raise SourceContractError("northbound base URL must be an origin")
    return f"{parts.scheme}://{parts.netloc}"


def _fail_code(payload: dict[str, Any]) -> int | None:
    code = payload.get("failCode")
    if isinstance(code, bool) or not isinstance(code, int):
        return None
    return code


class NorthboundClient:
    source_key = "northbound"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if not settings.northbound_base_url.strip():
            raise SourceContractError("northbound base URL is missing")
        self._origin = _origin(settings.northbound_base_url)
        self._user_name = settings.northbound_user_name
        self._system_code = settings.northbound_system_code
        self.timeout_seconds = settings.source_timeout_seconds
        self._now = now or (lambda: datetime.now(UTC))
        self._client = client or httpx.Client(
            timeout=self.timeout_seconds,
            trust_env=False,
        )
        self._token: str | None = None
        self._expires_at: datetime | None = None

    def __repr__(self) -> str:
        return "NorthboundClient(source_key='northbound')"

    def close(self) -> None:
        self._client.close()

    def post_json(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        """POST a data API with the current ``XSRF-TOKEN``.

        Login runs only when there is no token, the token is expired, or the
        body says ``failCode`` 305. A 305 is followed by one new login and one
        retry. Any other ``failCode`` is returned unchanged.
        """
        self._ensure_token()
        payload = self._data(path, body)
        if _fail_code(payload) == _NOT_ONLINE:
            self._login()
            payload = self._data(path, body)
        if _fail_code(payload) != _NOT_ONLINE:
            self._expires_at = self._clock() + _TOKEN_TTL
        return payload

    def fetch_assets(self) -> list[SourceAsset]:
        raise SourceContractError(_NOT_MAPPED)

    def fetch_readings(
        self, window_start: datetime, window_end: datetime
    ) -> SourceBatch:
        raise SourceContractError(_NOT_MAPPED)

    def fetch_history(
        self, start: datetime, end: datetime
    ) -> Iterator[SourceBatch]:
        raise SourceContractError(_NOT_MAPPED)

    def health(self) -> SourceHealth:
        raise SourceContractError(_NOT_MAPPED)

    def _ensure_token(self) -> None:
        expires_at = self._expires_at
        if (
            self._token is not None
            and expires_at is not None
            and self._clock() < expires_at
        ):
            return
        self._login()

    def _login(self) -> None:
        body = self._credentials()
        self._token = None
        self._expires_at = None
        response = self._send(
            "/thirdData/login",
            body,
            {"Content-Type": _JSON},
        )
        payload = self._object(response)
        code = _fail_code(payload)
        if payload.get("success") is not True or code != 0:
            label = "unknown" if code is None else str(code)
            raise SourceContractError(f"northbound login failed ({label})")
        token = response.headers.get(_TOKEN_HEADER, "").strip()
        if not token:
            raise SourceContractError(
                "northbound login response has no XSRF-TOKEN"
            )
        self._token = token
        self._expires_at = self._clock() + _TOKEN_TTL

    def _credentials(self) -> dict[str, str]:
        user_name = self._user_name.get_secret_value()
        system_code = self._system_code.get_secret_value()
        if not user_name.strip() or not system_code.strip():
            raise SourceContractError("northbound credentials are missing")
        return {"userName": user_name, "systemCode": system_code}

    def _data(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        token = self._token
        if token is None:
            raise SourceContractError("northbound token is missing")
        return self._object(
            self._send(
                path,
                body,
                {
                    _TOKEN_HEADER: token,
                    "Content-Type": _JSON,
                    "Accept": _ACCEPT,
                },
            )
        )

    def _send(
        self, path: str, body: dict[str, Any], headers: dict[str, str]
    ) -> httpx.Response:
        try:
            return self._client.post(
                self._absolute(path),
                content=json.dumps(body).encode("utf-8"),
                headers=headers,
                timeout=self.timeout_seconds,
            )
        except httpx.TransportError as exc:
            raise SourceUnavailableError(
                "northbound source is unavailable"
            ) from exc

    def _object(self, response: httpx.Response) -> dict[str, Any]:
        if response.status_code >= 500:
            raise SourceUnavailableError(
                f"northbound source returned {response.status_code}"
            )
        if response.status_code != 200:
            raise SourceContractError(
                f"northbound source returned {response.status_code}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise SourceContractError("northbound response is not JSON") from exc
        if not isinstance(payload, dict):
            raise SourceContractError("northbound response must be an object")
        return payload

    def _absolute(self, path: str) -> str:
        if not path.startswith("/thirdData/"):
            raise SourceContractError(
                "northbound path must start with /thirdData/"
            )
        return f"{self._origin}{path}"

    def _clock(self) -> datetime:
        current = self._now()
        if current.tzinfo is None:
            raise SourceContractError("northbound clock must be timezone-aware")
        return current.astimezone(UTC)
