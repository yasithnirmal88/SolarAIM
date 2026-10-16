import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.cli.baselines import run_rebuild_baselines
from app.cli.ingest import run_backfill, run_cycle_command, run_sync_assets
from app.cli.seed import SeedError, SeedSummary, seed_demo
from app.cli.users import run_create_user
from app.database.application import get_application_session_factory

_ALEMBIC_CONFIGS = ("alembic.app.ini", "alembic.telemetry.ini")
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_USAGE = """\
usage: python -m app.cli {migrate,seed,sync-assets,run-cycle,backfill,rebuild-baselines,create-user}
       python -m app.cli run-cycle --window-start <ISO-8601>
       python -m app.cli backfill --days N
       python -m app.cli backfill --from <ISO-8601> --to <ISO-8601>
       python -m app.cli rebuild-baselines [--window-days N]
       python -m app.cli create-user --username NAME [--email EMAIL]"""


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help"}:
        print(_USAGE, file=sys.stderr)
        return 2 if not args else 0
    if args[0] == "migrate":
        return run_migrate()
    if args[0] == "seed":
        return run_seed()
    if args[0] == "sync-assets":
        return run_sync_assets(args[1:])
    if args[0] == "run-cycle":
        return run_cycle_command(args[1:])
    if args[0] == "backfill":
        return run_backfill(args[1:])
    if args[0] == "rebuild-baselines":
        return run_rebuild_baselines(args[1:])
    if args[0] == "create-user":
        return run_create_user(args[1:])
    print(f"unknown command: {args[0]}", file=sys.stderr)
    return 2


def run_migrate() -> int:
    for name in _ALEMBIC_CONFIGS:
        command.upgrade(Config(str(_BACKEND_DIR / name)), "head")
    return 0


def run_seed() -> int:
    password = os.environ.get("SEED_MASTER_PASSWORD", "")
    if password.strip() == "":
        print("SEED_MASTER_PASSWORD is required", file=sys.stderr)
        return 1

    session = get_application_session_factory()()
    try:
        summary = seed_demo(session, password)
        session.commit()
    except SeedError as exc:
        session.rollback()
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        session.rollback()
        print(f"seed failed: {_redact(str(exc), password)}", file=sys.stderr)
        return 1
    finally:
        session.close()

    print(_format_summary(summary))
    return 0


def _format_summary(summary: SeedSummary) -> str:
    return (
        f"plants_created={summary.plants_created} "
        f"inverters_created={summary.inverters_created} "
        f"strings_created={summary.strings_created} "
        f"panels_created={summary.panels_created} "
        f"users_created={summary.users_created}"
    )


def _redact(message: str, password: str) -> str:
    if password and password in message:
        return message.replace(password, "***")
    return message


if __name__ == "__main__":
    raise SystemExit(main())
