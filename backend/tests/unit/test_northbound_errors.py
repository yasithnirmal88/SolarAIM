import httpx
import pytest

from app.sources.base import SourceContractError, SourceUnavailableError
from app.sources.northbound.errors import (
    raise_for_data_payload,
    raise_for_login_payload,
    response_object,
)


def _body(code: int, *, success: bool = False) -> dict[str, object]:
    return {
        "data": None,
        "success": success,
        "failCode": code,
        "params": {},
        "message": "",
    }


def test_documented_unavailable_failcode_raises_source_unavailable() -> None:
    with pytest.raises(SourceUnavailableError, match=r"\(20200\)"):
        raise_for_data_payload(_body(20200), "plant list")


def test_documented_contract_failcode_raises_source_contract_error() -> None:
    with pytest.raises(SourceContractError, match="failCode 20003"):
        raise_for_data_payload(_body(20003), "plant list")


def test_login_failcode_407_is_unavailable() -> None:
    with pytest.raises(SourceUnavailableError, match=r"\(407\)"):
        raise_for_login_payload(_body(407))


def test_http_400_is_contract_error() -> None:
    with pytest.raises(SourceContractError, match="400"):
        response_object(httpx.Response(400, json=_body(0, success=False)))
