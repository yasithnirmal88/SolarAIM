"""Return the end-to-end databases to a known state. Test mode only.

Every application and telemetry table is emptied except roles, the master
user and its role assignment. The catalog seed and the demo scenario then run
again, so each Playwright run starts with one open alert, one flagged string
and one monitored toggle string. Databases whose name does not end in
``_e2e`` or ``_test`` are refused even in test mode.
"""

from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME
from app.cli.seed import seed_demo
from app.core.config import Settings
from app.database.base import ApplicationBase, TelemetryBase
from app.models.application.role import UserRole
from app.models.application.user import User
from app.repositories.users import UserRepository
from app.services.operations.demo_scenario import DemoScenario, run_demo_scenario

_KEEP = frozenset({"roles", "users", "user_roles"})
_ALLOWED_SUFFIXES = ("_e2e", "_test")
# Only used when the master user is missing, which is refused below.
_UNUSED_PASSWORD = "not-used-master-exists"


class ResetRefused(Exception):
    """The reset would touch a database that is not a test database."""


def reset_for_e2e(
    application: Session, telemetry: Session, settings: Settings
) -> DemoScenario:
    if settings.app_env != "test":
        raise ResetRefused("reset is only available when APP_ENV=test")
    for session in (application, telemetry):
        name = session.get_bind().url.database or ""
        if not name.endswith(_ALLOWED_SUFFIXES):
            raise ResetRefused(f"refusing to reset database {name!r}")
    master = UserRepository(application).get_by_username(MASTER_USERNAME)
    if master is None:
        raise ResetRefused("the master user must exist before a reset")

    _truncate(
        application,
        [
            table.name
            for table in ApplicationBase.metadata.sorted_tables
            if table.name not in _KEEP
        ],
    )
    application.execute(delete(UserRole).where(UserRole.user_id != master.id))
    application.execute(delete(User).where(User.id != master.id))
    _truncate(telemetry, [table.name for table in TelemetryBase.metadata.sorted_tables])
    application.commit()
    telemetry.commit()

    seed_demo(application, _UNUSED_PASSWORD)
    application.commit()
    return run_demo_scenario(application, telemetry, settings)


def _truncate(session: Session, tables: list[str]) -> None:
    if not tables:
        return
    quoted = ", ".join(f'"{name}"' for name in tables)
    session.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))
