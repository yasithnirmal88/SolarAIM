"""Operator command to rebuild baselines for every plant."""

import sys

from app.core.config import get_settings
from app.database.application import get_application_session_factory
from app.database.telemetry import get_telemetry_session_factory
from app.repositories.assets import AssetRepository
from app.services.baseline.builder import BaselineBuildReport, BaselineBuilder

_USAGE = "usage: python -m app.cli rebuild-baselines [--window-days N]"


class CliUsageError(Exception):
    """The command line is not valid."""


def run_rebuild_baselines(argv: list[str] | None = None) -> int:
    args = [] if argv is None else argv
    if args in (["-h"], ["--help"]):
        print(_USAGE, file=sys.stderr)
        return 0
    try:
        window_days = _window_days(args)
    except CliUsageError as exc:
        print(str(exc), file=sys.stderr)
        print(_USAGE, file=sys.stderr)
        return 2

    try:
        settings = get_settings()
        application = get_application_session_factory()()
        telemetry = get_telemetry_session_factory()()
        try:
            plants = [
                (plant.id, plant.code)
                for plant in AssetRepository(application).list_plants()
            ]
            builder = BaselineBuilder(application, telemetry, settings)
            for plant_id, code in plants:
                report = builder.rebuild(plant_id, window_days)
                print(_format_report(code, report))
        except Exception as exc:
            application.rollback()
            print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        finally:
            application.close()
            telemetry.close()
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


def _window_days(argv: list[str]) -> int | None:
    if not argv:
        return None
    if argv[0] != "--window-days" or len(argv) > 2:
        raise CliUsageError(f"unknown argument: {argv[0]}")
    if len(argv) != 2:
        raise CliUsageError("missing value for --window-days")
    value = argv[1]
    if not value.isdigit() or int(value) < 1:
        raise CliUsageError("--window-days must be a positive integer")
    return int(value)


def _format_report(code: str, report: BaselineBuildReport) -> str:
    version = "none" if report.version is None else str(report.version)
    if report.built_from_start is None or report.built_from_end is None:
        window = ""
    else:
        window = (
            f"{report.built_from_start.isoformat()}"
            f"..{report.built_from_end.isoformat()}"
        )
    covered = report.strings_with_string_cells
    monitored = covered + len(report.strings_insufficient)
    insufficient = ",".join(report.strings_insufficient)
    return (
        f"code={code} version={version} window={window} "
        f"samples_used={report.samples_used} "
        f"cells_written={report.cells_written} "
        f"coverage={covered}/{monitored} insufficient={insufficient}"
        f" no_samples={len(report.strings_without_samples)}"
    )
