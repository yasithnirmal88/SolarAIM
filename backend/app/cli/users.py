"""Create an additional account. The CLI assigns Administrator."""

import os
import sys

from app.cli.catalog import user_id
from app.database.application import get_application_session_factory
from app.models.application.user import User
from app.repositories.base import RepositoryError
from app.repositories.roles import RoleRepository
from app.repositories.users import UserRepository
from app.services.auth.roles import ROLE_ADMINISTRATOR, ensure_fixed_roles
from app.services.auth.service import hash_password

_USAGE = "usage: python -m app.cli create-user --username NAME [--email EMAIL]"
_USERNAME_MAX = 64
_EMAIL_MAX = 320


class CliUsageError(Exception):
    """The command line is not valid."""


def run_create_user(argv: list[str] | None = None) -> int:
    args = [] if argv is None else argv
    if args in (["-h"], ["--help"]):
        print(_USAGE, file=sys.stderr)
        return 0
    try:
        username, email = _parse(args)
    except CliUsageError as exc:
        print(str(exc), file=sys.stderr)
        print(_USAGE, file=sys.stderr)
        return 2

    password = os.environ.get("CREATE_USER_PASSWORD", "")
    if password.strip() == "":
        print("CREATE_USER_PASSWORD is required", file=sys.stderr)
        return 1

    session = get_application_session_factory()()
    try:
        user = User(
            id=user_id(username),
            username=username,
            email=email,
            password_hash=hash_password(password),
            active=True,
        )
        UserRepository(session).add(user)
        ensure_fixed_roles(session)
        RoleRepository(session).assign(user.id, ROLE_ADMINISTRATOR)
        created_id = user.id
        session.commit()
    except RepositoryError as exc:
        session.rollback()
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        session.rollback()
        print(
            f"create-user failed: {_redact(str(exc), password)}",
            file=sys.stderr,
        )
        return 1
    finally:
        session.close()

    print(f"created username={username} id={created_id}")
    return 0


def _parse(argv: list[str]) -> tuple[str, str | None]:
    username: str | None = None
    email: str | None = None
    index = 0
    while index < len(argv):
        flag = argv[index]
        if flag == "--username":
            username = _value(argv, index, flag)
            index += 2
        elif flag == "--email":
            email = _value(argv, index, flag)
            index += 2
        else:
            raise CliUsageError(f"unknown argument: {flag}")
    if username is None or username.strip() == "":
        raise CliUsageError("missing --username")
    username = username.strip()
    if len(username) > _USERNAME_MAX:
        raise CliUsageError(
            f"--username must be at most {_USERNAME_MAX} characters"
        )
    if email is None:
        return username, None
    email = email.strip()
    if email == "":
        raise CliUsageError("missing value for --email")
    if len(email) > _EMAIL_MAX:
        raise CliUsageError(f"--email must be at most {_EMAIL_MAX} characters")
    return username, email


def _value(argv: list[str], index: int, flag: str) -> str:
    if index + 1 >= len(argv):
        raise CliUsageError(f"missing value for {flag}")
    return argv[index + 1]


def _redact(message: str, password: str) -> str:
    if password and password in message:
        return message.replace(password, "***")
    return message
