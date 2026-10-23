"""Map Northbound HTTP bodies and status codes to source exceptions (ADR-0008)."""

from typing import Any

import httpx

from app.sources.base import SourceContractError, SourceUnavailableError

# Three attempts. After each unavailable response, sleep 0.5s, then 1s, then 2s.
BACKOFF_SECONDS = (0.5, 1.0, 2.0)

# Section 6.1: not online. Login once and retry the data call.
NOT_ONLINE = 305

_UNAVAILABLE_FAIL_CODES = frozenset(
    {20004, 305, 407, 429, 20200, 20614, 20618, 20626, 30008}
)


def fail_code_from_payload(payload: dict[str, Any]) -> int | None:
    code = payload.get("failCode")
    if isinstance(code, bool) or not isinstance(code, int):
        return None
    return code


def is_unavailable_fail_code(code: int | None) -> bool:
    return code in _UNAVAILABLE_FAIL_CODES


def raise_for_data_payload(payload: dict[str, Any], label: str) -> None:
    """Raise when a data API body is not success with failCode 0."""
    code = fail_code_from_payload(payload)
    if payload.get("success") is True and code == 0:
        return
    if is_unavailable_fail_code(code):
        raise SourceUnavailableError(f"northbound {label} is unavailable ({code})")
    if code is None:
        raise SourceContractError(f"northbound {label} call failed")
    raise SourceContractError(f"northbound {label} returned failCode {code}")


def raise_for_login_payload(payload: dict[str, Any]) -> None:
    """Raise when login is not success with failCode 0."""
    code = fail_code_from_payload(payload)
    if payload.get("success") is True and code == 0:
        return
    if is_unavailable_fail_code(code):
        raise SourceUnavailableError(f"northbound login is unavailable ({code})")
    label = "unknown" if code is None else str(code)
    raise SourceContractError(f"northbound login failed ({label})")


def response_object(response: httpx.Response) -> dict[str, Any]:
    if response.status_code >= 500:
        raise SourceUnavailableError(
            f"northbound source returned {response.status_code}"
        )
    if response.status_code == 400:
        raise SourceContractError("northbound source returned 400")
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
