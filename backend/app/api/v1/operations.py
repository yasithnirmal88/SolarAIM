from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import (
    get_app_session,
    get_telemetry_session,
    require_permission,
)
from app.models.application.assets import AssetSourceMapping
from app.models.application.user import User
from app.schemas.operations import (
    AssetMappingProposalResponse,
    AssetMappingResponse,
    AssetMappingsResponse,
    BaselineBuildReportResponse,
    ConfirmAssetMappingRequest,
    CycleEvaluationSummary,
    RebuildBaselinesRequest,
    RebuildBaselinesResponse,
    RunCycleRequest,
    RunCycleResponse,
    SourceHealthResponse,
    SyncAssetsResponse,
)
from app.schemas.notifications import (
    DigestHistoryItem,
    DigestHistoryResponse,
    SendDigestResponse,
    TestNotificationResponse,
    TestNotificationResult,
)
from app.services.assets.mapping import MappingProposal
from app.services.notifications.config import HOURLY_DIGEST
from app.services.notifications.service import NotificationService
from app.services.operations.service import CycleRun, OperationsService

router = APIRouter(prefix="/operations", tags=["operations"])


def _evaluation(result: CycleRun) -> CycleEvaluationSummary | None:
    evaluation = result.evaluation
    if evaluation is None:
        return None
    return CycleEvaluationSummary(
        cycle_id=evaluation.cycle_id,
        status=evaluation.status,
        skip_reason=evaluation.skip_reason,
        normal=evaluation.normal,
        abnormal=evaluation.abnormal,
        ineligible=evaluation.ineligible,
        flags=evaluation.flags,
        confirmations=evaluation.confirmations,
        refreshes=evaluation.refreshes,
        recoveries=evaluation.recoveries,
    )


def _cycle(result: CycleRun) -> RunCycleResponse:
    return RunCycleResponse(
        cycle_id=result.cycle_id,
        status=result.status,
        window_start=result.window_start,
        window_end=result.window_end,
        readings_received=result.readings_received,
        readings_stored=result.readings_stored,
        readings_rejected=result.readings_rejected,
        error_summary=result.error_summary,
        evaluation=_evaluation(result),
    )


@router.post(
    "/run-cycle",
    summary="Run one ingestion cycle",
    description=(
        "Ingest one window and evaluate it when the window starts at or after "
        "the latest evaluated window for the source. An older or repeated "
        "window is ingested and reported as skipped."
    ),
)
def run_cycle(
    body: RunCycleRequest,
    request: Request,
    _user: User = Depends(require_permission("run_operations")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> RunCycleResponse:
    result = OperationsService(
        application, telemetry, request.app.state.settings
    ).run_cycle(body.window_start)
    return _cycle(result)


@router.post(
    "/rebuild-baselines",
    summary="Rebuild baselines",
    description="Rebuild baselines for every active plant.",
)
def rebuild_baselines(
    request: Request,
    body: RebuildBaselinesRequest | None = None,
    _user: User = Depends(require_permission("run_operations")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> RebuildBaselinesResponse:
    window_days = None if body is None else body.window_days
    reports = OperationsService(
        application, telemetry, request.app.state.settings
    ).rebuild_baselines(window_days)
    return RebuildBaselinesResponse(
        reports=[
            BaselineBuildReportResponse(
                plant_id=report.plant_id,
                version=report.version,
                built_from_start=report.built_from_start,
                built_from_end=report.built_from_end,
                samples_used=report.samples_used,
                cells_written=report.cells_written,
                strings_with_string_cells=report.strings_with_string_cells,
                strings_insufficient=list(report.strings_insufficient),
                strings_without_samples=list(report.strings_without_samples),
            )
            for report in reports
        ]
    )


@router.post(
    "/sync-assets",
    summary="Sync assets from the source",
    description="Sync plants, inverters, and strings from the configured source.",
)
def sync_assets(
    request: Request,
    _user: User = Depends(require_permission("run_operations")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> SyncAssetsResponse:
    result = OperationsService(
        application, telemetry, request.app.state.settings
    ).sync_assets()
    return SyncAssetsResponse(
        created=result.created,
        updated=result.updated,
        unchanged=result.unchanged,
    )


@router.get(
    "/source-health",
    summary="Read source health",
    description="Return whether the configured source is reachable.",
)
def source_health(
    request: Request,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> SourceHealthResponse:
    health = OperationsService(
        application, telemetry, request.app.state.settings
    ).source_health()
    return SourceHealthResponse(ok=health.ok, source_time=health.source_time)


def _proposal(row: MappingProposal) -> AssetMappingProposalResponse:
    return AssetMappingProposalResponse(
        asset_type=row.asset_type,
        asset_id=row.asset_id,
        source_key=row.source_key,
        source_asset_id=row.source_asset_id,
        code=row.code,
    )


def _confirmed(row: AssetSourceMapping) -> AssetMappingResponse:
    return AssetMappingResponse(
        id=row.id,
        asset_type=row.asset_type,
        asset_id=row.asset_id,
        source_key=row.source_key,
        source_asset_id=row.source_asset_id,
        confirmed_at=row.confirmed_at,
    )


@router.get(
    "/asset-mappings",
    summary="List asset mappings",
    description=(
        "Return confirmed mappings and proposals for the configured source. "
        "Proposals are computed on read and are not stored."
    ),
)
def list_asset_mappings(
    request: Request,
    _user: User = Depends(require_permission("run_operations")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> AssetMappingsResponse:
    listing = OperationsService(
        application, telemetry, request.app.state.settings
    ).list_asset_mappings()
    return AssetMappingsResponse(
        confirmed=[_confirmed(row) for row in listing.confirmed],
        proposed=[_proposal(row) for row in listing.proposed],
    )


@router.post(
    "/asset-mappings",
    summary="Confirm an asset mapping",
    description=(
        "Store one confirmed source identity for an existing asset. "
        "Does not change the asset."
    ),
)
def confirm_asset_mapping(
    body: ConfirmAssetMappingRequest,
    request: Request,
    _user: User = Depends(require_permission("run_operations")),
    application: Session = Depends(get_app_session),
    telemetry: Session = Depends(get_telemetry_session),
) -> AssetMappingResponse:
    mapping = OperationsService(
        application, telemetry, request.app.state.settings
    ).confirm_asset_mapping(
        body.asset_type,
        body.asset_id,
        body.source_key,
        body.source_asset_id,
    )
    return _confirmed(mapping)


@router.post(
    "/test-notification",
    summary="Send a test notification",
    description=(
        "Send one test email to each configured recipient. "
        "The message is not stored on an alert."
    ),
)
def test_notification(
    request: Request,
    _user: User = Depends(require_permission("run_operations")),
    application: Session = Depends(get_app_session),
) -> TestNotificationResponse:
    results = NotificationService(
        application, request.app.state.settings
    ).send_test()
    return TestNotificationResponse(
        results=[
            TestNotificationResult(
                recipient=result.recipient,
                status=result.status,
                error=result.error,
            )
            for result in results
        ]
    )


def _mode(service: NotificationService) -> Literal["immediate", "hourly_digest"]:
    return "hourly_digest" if service.delivery_mode() == HOURLY_DIGEST else "immediate"


@router.get(
    "/digests",
    summary="List notification digests",
    description=(
        "Return the newest hourly digest deliveries, one row per recipient "
        "and window, with the current delivery mode."
    ),
)
def list_digests(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    _user: User = Depends(require_permission("view")),
    application: Session = Depends(get_app_session),
) -> DigestHistoryResponse:
    service = NotificationService(application, request.app.state.settings)
    items: list[DigestHistoryItem] = []
    for row in service.list_digests(limit):
        if row.window_start is None or row.window_end is None:
            continue
        items.append(
            DigestHistoryItem(
                id=row.id,
                recipient=row.recipient,
                window_start=row.window_start,
                window_end=row.window_end,
                status=row.status,  # type: ignore[arg-type]
                attempts=row.attempts,
                last_error=row.last_error,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
        )
    return DigestHistoryResponse(delivery_mode=_mode(service), items=items)


@router.post(
    "/send-digest",
    summary="Send the hourly digest now",
    description=(
        "Send the digest for the previous whole UTC hour, as the hourly job "
        "does. Does nothing unless notifications.delivery_mode is "
        "hourly_digest. A recipient that already has this window is skipped."
    ),
)
def send_digest(
    request: Request,
    _user: User = Depends(require_permission("run_operations")),
    application: Session = Depends(get_app_session),
) -> SendDigestResponse:
    service = NotificationService(application, request.app.state.settings)
    written = service.send_digest()
    return SendDigestResponse(delivery_mode=_mode(service), written=written)
