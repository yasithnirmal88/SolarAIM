"""Operator commands for asset sync, one cycle, and historical backfill.

``--days`` and date-only ``--from`` / ``--to`` are plant-local calendar days.
The zone is the source plant's ``timezone`` extra, or the application plant
row when the catalog has none. The range is half-open. Each day is passed to
``fetch_history`` as UTC bounds, so the cycle window is that local day stored
in UTC. The end is capped at the latest completed cycle boundary in source
time, so the scheduler continues from where backfill stopped instead of
waiting for the next local midnight.
"""

import re
import sys
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.config import get_settings
from app.database.application import get_application_session_factory
from app.database.telemetry import get_telemetry_session_factory
from app.repositories.assets import AssetRepository
from app.scheduler.windows import floor_to_interval
from app.services.assets.mapping import AssetMappingService, MappingDryRun
from app.services.assets.service import AssetSyncError, AssetSyncService
from app.services.ingestion.service import (
    BackfillDay,
    IngestionCycleResult,
    IngestionService,
)
from app.sources.base import (
    ExternalSourceClient,
    SourceContractError,
    SourceUnavailableError,
)
from app.sources.registry import get_source_client

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ADAPTERS = frozenset({"mock", "northbound", "fake"})
_SYNC_USAGE = (
    "usage: python -m app.cli sync-assets "
    "[--source {mock,northbound,fake}] [--dry-run]"
)
_RUN_CYCLE_USAGE = "usage: python -m app.cli run-cycle --window-start <ISO-8601>"
_BACKFILL_USAGE = (
    "usage: python -m app.cli backfill --days N\n"
    "       python -m app.cli backfill --from <ISO-8601> --to <ISO-8601>"
)


class CliUsageError(Exception):
    """The command line is not valid."""


def run_sync_assets(argv: list[str] | None = None) -> int:
    args = [] if argv is None else argv
    if args in (["-h"], ["--help"]):
        print(_SYNC_USAGE, file=sys.stderr)
        return 0
    try:
        source_name, dry_run = _parse_sync_args(args)
    except CliUsageError as exc:
        print(str(exc), file=sys.stderr)
        print(_SYNC_USAGE, file=sys.stderr)
        return 2

    if not dry_run and _selected_adapter(source_name) == "northbound":
        print("northbound sync-assets requires --dry-run", file=sys.stderr)
        print(_SYNC_USAGE, file=sys.stderr)
        return 2

    try:
        source = _client_for(source_name)
    except (NotImplementedError, SourceContractError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    session = get_application_session_factory()()
    try:
        if dry_run:
            report = AssetMappingService(session).dry_run(source)
            session.rollback()
        else:
            result = AssetSyncService(session, source).sync(source.source_key)
            session.commit()
    except (SourceUnavailableError, SourceContractError, AssetSyncError) as exc:
        session.rollback()
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()

    if dry_run:
        _print_dry_run(report)
        return 0
    print(
        f"created={result.created} updated={result.updated} "
        f"unchanged={result.unchanged}"
    )
    return 0


def _parse_sync_args(argv: list[str]) -> tuple[str | None, bool]:
    source_name: str | None = None
    dry_run = False
    index = 0
    while index < len(argv):
        flag = argv[index]
        if flag == "--dry-run":
            if dry_run:
                raise CliUsageError("duplicate argument: --dry-run")
            dry_run = True
            index += 1
            continue
        if flag == "--source":
            if source_name is not None:
                raise CliUsageError("duplicate argument: --source")
            if index + 1 >= len(argv):
                raise CliUsageError("missing value for --source")
            source_name = argv[index + 1]
            index += 2
            continue
        raise CliUsageError(f"unknown argument: {flag}")
    if source_name is not None and source_name not in _ADAPTERS:
        raise CliUsageError("--source must be mock, northbound, or fake")
    return source_name, dry_run


def _selected_adapter(source_name: str | None) -> str:
    if source_name is not None:
        return source_name
    return get_settings().source_adapter


def _client_for(source_name: str | None) -> ExternalSourceClient:
    settings = get_settings()
    if source_name is None:
        return get_source_client(settings)
    return get_source_client(
        settings.model_copy(update={"source_adapter": source_name})
    )


def _print_dry_run(report: MappingDryRun) -> None:
    for row in report.proposed:
        print(
            "proposed "
            f"asset_type={row.asset_type} "
            f"asset_id={row.asset_id} "
            f"source_key={row.source_key} "
            f"source_asset_id={row.source_asset_id} "
            f"code={row.code}"
        )
    for row in report.unmatched:
        print(
            "unmatched "
            f"asset_type={row.asset_type} "
            f"source_key={row.source_key} "
            f"source_asset_id={row.source_asset_id} "
            f"code={row.code}"
        )


def run_cycle_command(argv: list[str] | None = None) -> int:
    args = [] if argv is None else argv
    if args in (["-h"], ["--help"]):
        print(_RUN_CYCLE_USAGE, file=sys.stderr)
        return 0
    if len(args) != 2 or args[0] != "--window-start":
        print(_RUN_CYCLE_USAGE, file=sys.stderr)
        return 2
    try:
        window_start = _parse_timestamp(args[1])
    except CliUsageError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    try:
        settings = get_settings()
        source = get_source_client(settings)
    except (NotImplementedError, SourceContractError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    application = get_application_session_factory()()
    telemetry = get_telemetry_session_factory()()
    try:
        result = IngestionService(
            application, telemetry, source, settings
        ).run_cycle(window_start)
    except ValueError as exc:
        application.rollback()
        telemetry.rollback()
        print(str(exc), file=sys.stderr)
        return 2
    except (SourceUnavailableError, SourceContractError) as exc:
        application.rollback()
        telemetry.rollback()
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        application.close()
        telemetry.close()

    print(_format_cycle(result))
    return 0


def run_backfill(argv: list[str] | None = None) -> int:
    args = [] if argv is None else argv
    if args in (["-h"], ["--help"]):
        print(_BACKFILL_USAGE, file=sys.stderr)
        return 0
    try:
        days, start_text, end_text = _parse_backfill_args(args)
    except CliUsageError as exc:
        print(str(exc), file=sys.stderr)
        print(_BACKFILL_USAGE, file=sys.stderr)
        return 2

    try:
        settings = get_settings()
        source = get_source_client(settings)
        start, end = resolve_backfill_range(
            source,
            days=days,
            start=start_text,
            end=end_text,
            interval_minutes=settings.cycle_interval_minutes,
        )
    except CliUsageError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (
        NotImplementedError,
        SourceUnavailableError,
        SourceContractError,
        ValueError,
        ZoneInfoNotFoundError,
    ) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    application = get_application_session_factory()()
    telemetry = get_telemetry_session_factory()()
    try:
        service = IngestionService(application, telemetry, source, settings)
        for day in service.backfill(start, end):
            print(_format_day(day))
    except (SourceUnavailableError, SourceContractError, ValueError) as exc:
        application.rollback()
        telemetry.rollback()
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        application.close()
        telemetry.close()
    return 0


def resolve_backfill_range(
    source: ExternalSourceClient,
    *,
    days: int | None,
    start: str | None,
    end: str | None,
    interval_minutes: int,
) -> tuple[datetime, datetime]:
    health = source.health()
    if not health.ok or health.source_time is None:
        raise ValueError("source time is unavailable")
    if days is not None:
        start_at, end_at = _recent_local_days(
            health.source_time, _plant_zone(source), days
        )
    else:
        if start is None or end is None:
            raise CliUsageError("use --days N or both --from and --to")
        zone = _zone_if_needed(source, start, end)
        start_at = _parse_bound(start, zone)
        end_at = _parse_bound(end, zone)
        if end_at <= start_at:
            raise CliUsageError("--to must be after --from")
    end_at = min(end_at, floor_to_interval(health.source_time, interval_minutes))
    if end_at <= start_at:
        raise ValueError("nothing to backfill before the latest source window")
    return start_at, end_at


def _recent_local_days(
    source_time: datetime, zone: ZoneInfo, days: int
) -> tuple[datetime, datetime]:
    if source_time.tzinfo is None or source_time.utcoffset() is None:
        raise ValueError("source time must be timezone-aware")
    local_today = source_time.astimezone(zone).date()
    end_day = local_today + timedelta(days=1)
    start_day = end_day - timedelta(days=days)
    return _local_midnight(start_day, zone), _local_midnight(end_day, zone)


def _local_midnight(day: date, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=zone).astimezone(UTC)


def _plant_zone(source: ExternalSourceClient) -> ZoneInfo:
    name = _source_plant_timezone(source)
    if name is None:
        name = _stored_plant_timezone()
    if not name:
        raise ValueError("plant timezone is missing")
    return ZoneInfo(name)


def _source_plant_timezone(source: ExternalSourceClient) -> str | None:
    for asset in source.fetch_assets():
        if asset.kind != "plant":
            continue
        name = asset.extra.get("timezone", "").strip()
        if name:
            return name
    return None


def _stored_plant_timezone() -> str | None:
    session = get_application_session_factory()()
    try:
        plants = AssetRepository(session).list_plants()
        names = [plant.timezone for plant in plants]
    finally:
        session.close()
    zones = {name.strip() for name in names if name and name.strip()}
    if len(zones) == 1:
        return next(iter(zones))
    if len(zones) > 1:
        raise ValueError("plant timezone is ambiguous")
    return None


def _zone_if_needed(
    source: ExternalSourceClient, start: str, end: str
) -> ZoneInfo | None:
    if _DATE.fullmatch(start) or _DATE.fullmatch(end):
        return _plant_zone(source)
    return None


def _parse_bound(value: str, zone: ZoneInfo | None) -> datetime:
    if _DATE.fullmatch(value):
        if zone is None:
            raise ValueError("plant timezone is missing")
        return _local_midnight(date.fromisoformat(value), zone)
    return _parse_timestamp(value)


def _parse_timestamp(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise CliUsageError(f"not an ISO-8601 timestamp: {value}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise CliUsageError("timestamp must include an offset")
    return parsed.astimezone(UTC)


def _parse_backfill_args(
    argv: list[str],
) -> tuple[int | None, str | None, str | None]:
    days: int | None = None
    start: str | None = None
    end: str | None = None
    index = 0
    while index < len(argv):
        flag = argv[index]
        if index + 1 >= len(argv):
            raise CliUsageError(f"missing value for {flag}")
        value = argv[index + 1]
        if flag == "--days":
            if not value.isdigit() or int(value) < 1:
                raise CliUsageError("--days must be a positive integer")
            days = int(value)
        elif flag == "--from":
            start = value
        elif flag == "--to":
            end = value
        else:
            raise CliUsageError(f"unknown argument: {flag}")
        index += 2
    if days is not None and (start is not None or end is not None):
        raise CliUsageError("use either --days or --from and --to")
    if days is None and (start is None or end is None):
        raise CliUsageError("use --days N or both --from and --to")
    return days, start, end


def _format_cycle(result: IngestionCycleResult) -> str:
    return (
        f"status={result.status} "
        f"window_start={result.window_start.isoformat()} "
        f"window_end={result.window_end.isoformat()} "
        f"readings_received={result.readings_received} "
        f"readings_stored={result.readings_stored} "
        f"readings_rejected={result.readings_rejected}"
    )


def _format_day(day: BackfillDay) -> str:
    window = (
        f"window_start={day.window_start.isoformat()} "
        f"window_end={day.window_end.isoformat()}"
    )
    result = day.result
    if day.skipped or result is None:
        return f"{window} skipped=true"
    return (
        f"{window} skipped=false status={result.status} "
        f"readings_received={result.readings_received} "
        f"readings_stored={result.readings_stored} "
        f"readings_rejected={result.readings_rejected}"
    )
