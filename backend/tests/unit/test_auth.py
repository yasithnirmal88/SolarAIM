import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.main import create_app
from app.models.application.user import User
from app.services.auth.service import (
    TokenError,
    decode_token,
    hash_password,
    issue_token,
    verify_password,
)


def test_password_hash_round_trip() -> None:
    hashed = hash_password("test-master-password")

    assert hashed.startswith("$argon2")
    assert verify_password("test-master-password", hashed) is True
    assert verify_password("other", hashed) is False


def test_issue_and_decode_token_round_trip() -> None:
    user = User(
        id=uuid.uuid4(),
        username="master",
        password_hash="stored-hash",
        active=True,
    )
    now = datetime.now(UTC)

    token, expires_at = issue_token(user, now, "Administrator")

    assert decode_token(token) == user.id
    assert expires_at == now + timedelta(minutes=720)


def test_decode_expired_token_raises() -> None:
    user = User(
        id=uuid.uuid4(),
        username="master",
        password_hash="stored-hash",
        active=True,
    )
    token, _ = issue_token(
        user, datetime.now(UTC) - timedelta(minutes=721), "Administrator"
    )

    with pytest.raises(TokenError):
        decode_token(token)


def test_openapi_includes_the_login_route() -> None:
    paths = create_app().openapi()["paths"]

    assert "/api/v1/auth/login" in paths
    assert "post" in paths["/api/v1/auth/login"]
