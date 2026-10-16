import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cli.__main__ import main
from app.cli.catalog import user_id
from app.models.application.user import User
from app.services.auth.service import verify_password


def test_create_user_inserts_a_row_whose_password_verifies(
    application_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    password = "extra-account-password"
    monkeypatch.setenv("CREATE_USER_PASSWORD", password)

    code = main(
        [
            "create-user",
            "--username",
            "operator",
            "--email",
            "operator@example.com",
        ]
    )
    captured = capsys.readouterr()

    assert code == 0, captured.err
    assert password not in captured.out
    assert password not in captured.err
    user = application_session.scalar(
        select(User).where(User.username == "operator")
    )
    assert user is not None
    assert user.id == user_id("operator")
    assert user.email == "operator@example.com"
    assert user.active is True
    assert verify_password(password, user.password_hash) is True


def test_duplicate_username_fails(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    application_session: Session,
) -> None:
    monkeypatch.setenv("CREATE_USER_PASSWORD", "extra-account-password")
    assert main(["create-user", "--username", "operator"]) == 0
    capsys.readouterr()

    code = main(["create-user", "--username", "operator"])
    captured = capsys.readouterr()

    assert code == 1
    assert "duplicate username" in captured.err
    count = application_session.scalar(
        select(func.count())
        .select_from(User)
        .where(User.username == "operator")
    )
    assert count == 1
