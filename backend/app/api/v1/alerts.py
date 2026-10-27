import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_app_session, require_permission
from app.models.application.alert import Alert
from app.models.application.anomaly import AnomalyEvaluation
from app.models.application.user import User
from app.schemas.alerts import (
    AlertDetailResponse,
    AlertGroupResponse,
    AlertResolveRequest,
    AlertResponse,
)
from app.schemas.common import Page
from app.schemas.evaluations import EvaluationResponse
from app.schemas.notifications import (
    NotificationHistoryItem,
    NotificationHistoryResponse,
)
from app.services.alerts.service import SHELVE_HOURS, AlertService, is_shelved
from app.services.analysis.queries import AnalysisQuery
from app.services.notifications.service import NotificationService

router = APIRouter(tags=["alerts"])


def _alert(alert: Alert) -> AlertResponse:
    return AlertResponse(
        id=alert.id,
        string_id=alert.string_id,
        fingerprint=alert.fingerprint,
        status=alert.status,
        severity=alert.severity,
        first_detected_at=alert.first_detected_at,
        confirmed_at=alert.confirmed_at,
        last_seen_at=alert.last_seen_at,
        recovered_at=alert.recovered_at,
        acknowledged_by=alert.acknowledged_by,
        acknowledged_at=alert.acknowledged_at,
        resolved_by=alert.resolved_by,
        resolved_at=alert.resolved_at,
        resolution_note=alert.resolution_note,
        shelved=is_shelved(alert),
        shelved_until=alert.shelved_until,
        shelved_by=alert.shelved_by,
        shelved_at=alert.shelved_at,
    )


def _evaluation(row: AnomalyEvaluation) -> EvaluationResponse:
    context: dict[str, Any] | None = row.context_json
    return EvaluationResponse(
        id=row.id,
        string_id=row.string_id,
        cycle_id=row.cycle_id,
        observed_at=row.observed_at,
        actual_current_a=row.actual_current_a,
        expected_current_a=row.expected_current_a,
        deviation_ratio=row.deviation_ratio,
        irradiance_w_m2=row.irradiance_w_m2,
        baseline_level=row.baseline_level,
        baseline_confidence=row.baseline_confidence,
        outcome=row.outcome,
        fingerprint=row.fingerprint,
        ineligibility_reason=row.ineligibility_reason,
        severity=row.severity,
        evaluated_at=row.evaluated_at,
        context_json=context,
    )


@router.get(
    "/plants/{plant_id}/alerts",
    summary="List alerts",
    description="Return alerts for one plant, newest first.",
)
def list_alerts(
    plant_id: uuid.UUID,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: Annotated[str | None, Query()] = None,
    severity: Annotated[str | None, Query()] = None,
    shelved: Annotated[
        bool | None,
        Query(description="true: only shelved alerts. false: hide shelved alerts."),
    ] = None,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> Page[AlertResponse]:
    page = AlertService(session).list(
        plant_id,
        status=status,
        severity=severity,
        shelved=shelved,
        limit=limit,
        offset=offset,
    )
    return Page(
        items=[_alert(alert) for alert in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/plants/{plant_id}/alert-groups",
    summary="List alert groups",
    description=(
        "Group a plant's alerts by string and fingerprint (type), with the "
        "count, first detection, last seen time and the newest alert. "
        "Status and severity filter the alerts before grouping. Newest last "
        "seen first."
    ),
)
def list_alert_groups(
    plant_id: uuid.UUID,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: Annotated[str | None, Query()] = None,
    severity: Annotated[str | None, Query()] = None,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> Page[AlertGroupResponse]:
    page = AlertService(session).groups(
        plant_id, status=status, severity=severity, limit=limit, offset=offset
    )
    return Page(
        items=[
            AlertGroupResponse(
                string_id=group.string_id,
                fingerprint=group.fingerprint,
                count=group.count,
                active_count=group.active_count,
                severity=group.severity,
                first_detected_at=group.first_detected_at,
                last_seen_at=group.last_seen_at,
                latest=_alert(group.latest),
            )
            for group in page.items
        ],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/alerts/{alert_id}",
    summary="Get an alert",
    description="Return one alert and the evaluations in its active window.",
)
def get_alert(
    alert_id: uuid.UUID,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> AlertDetailResponse:
    alert = AlertService(session).get(alert_id)
    timeline = AnalysisQuery(session).evaluations_inclusive(
        alert.string_id, alert.first_detected_at, alert.last_seen_at
    )
    return AlertDetailResponse(
        **_alert(alert).model_dump(),
        timeline=[_evaluation(row) for row in timeline],
    )


@router.get(
    "/alerts/{alert_id}/notifications",
    summary="List notification attempts",
    description="Return delivery history for one confirmed alert.",
)
def list_alert_notifications(
    alert_id: uuid.UUID,
    request: Request,
    _user: User = Depends(require_permission("view")),
    session: Session = Depends(get_app_session),
) -> NotificationHistoryResponse:
    rows = NotificationService(
        session, request.app.state.settings
    ).list_for_alert(alert_id)
    return NotificationHistoryResponse(
        items=[
            NotificationHistoryItem(
                id=row.id,
                alert_id=row.alert_id,
                kind="digest" if row.kind == "digest" else "alert",
                channel=row.channel,
                recipient=row.recipient,
                status=row.status,
                attempts=row.attempts,
                last_error=row.last_error,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            for row in rows
        ]
    )


@router.post(
    "/alerts/{alert_id}/acknowledge",
    summary="Acknowledge an alert",
    description="Move an open alert to acknowledged.",
)
def acknowledge_alert(
    alert_id: uuid.UUID,
    user: User = Depends(require_permission("acknowledge_alerts")),
    session: Session = Depends(get_app_session),
) -> AlertResponse:
    return _alert(AlertService(session).acknowledge(alert_id, user.id))


@router.post(
    "/alerts/{alert_id}/resolve",
    summary="Resolve an alert",
    description="Resolve an open or acknowledged alert. A note is required.",
)
def resolve_alert(
    alert_id: uuid.UUID,
    body: AlertResolveRequest,
    user: User = Depends(require_permission("resolve_alerts")),
    session: Session = Depends(get_app_session),
) -> AlertResponse:
    return _alert(AlertService(session).resolve(alert_id, user.id, body.note))


@router.post(
    "/alerts/{alert_id}/shelve",
    summary="Shelve an alert",
    description=(
        f"Hide an open or acknowledged alert for {SHELVE_HOURS} hours. Shelving "
        "again restarts the period. It unshelves by itself when the period "
        "ends. Needs the acknowledge permission. Audited."
    ),
)
def shelve_alert(
    alert_id: uuid.UUID,
    user: User = Depends(require_permission("acknowledge_alerts")),
    session: Session = Depends(get_app_session),
) -> AlertResponse:
    return _alert(AlertService(session).shelve(alert_id, user.id))


@router.post(
    "/alerts/{alert_id}/unshelve",
    summary="Unshelve an alert",
    description="End a shelf early. Needs the acknowledge permission. Audited.",
)
def unshelve_alert(
    alert_id: uuid.UUID,
    user: User = Depends(require_permission("acknowledge_alerts")),
    session: Session = Depends(get_app_session),
) -> AlertResponse:
    return _alert(AlertService(session).unshelve(alert_id, user.id))
