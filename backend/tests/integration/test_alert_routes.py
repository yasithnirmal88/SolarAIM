import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME, user_id
from app.main import create_app
from app.models.application.alert import Alert
from app.models.application.anomaly import AnomalyEvaluation
from app.models.application.assets import SolarString
from app.models.application.ingestion import IngestionCycle
from app.models.application.maintenance import MaintenanceTask
from app.models.application.user import User
from app.repositories.audit import AuditRepository
from app.repositories.users import UserRepository
from app.services.auth.service import hash_password
from tests.accounts import assign_role
from tests.conftest import AssetFactory

_PLANTS = "/api/v1/plants"
_STRINGS = "/api/v1/strings"
_ALERTS = "/api/v1/alerts"
_MAINTENANCE = "/api/v1/maintenance"
_MISSING = uuid.UUID("00000000-0000-0000-0000-000000000001")
_CALLER = user_id(MASTER_USERNAME)
_FIRST = datetime(2026, 1, 1, tzinfo=UTC)
_LAST = datetime(2026, 1, 12, tzinfo=UTC)


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def headers(application_session: Session, client: TestClient) -> dict[str, str]:
    password = os.environ["SEED_MASTER_PASSWORD"]
    user = UserRepository(application_session).add(
        User(
            id=_CALLER,
            username=MASTER_USERNAME,
            email=None,
            password_hash=hash_password(password),
            active=True,
        )
    )
    assign_role(application_session, user.id)
    application_session.commit()
    response = client.post(
        "/api/v1/auth/login",
        json={"username": MASTER_USERNAME, "password": password},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _alert(
    session: Session,
    string_id: uuid.UUID,
    *,
    fingerprint: str,
    status: str,
    severity: str,
    confirmed_at: datetime,
    first_detected_at: datetime | None = None,
    last_seen_at: datetime | None = None,
) -> Alert:
    alert = Alert(
        string_id=string_id,
        fingerprint=fingerprint,
        status=status,
        severity=severity,
        first_detected_at=first_detected_at or confirmed_at,
        confirmed_at=confirmed_at,
        last_seen_at=last_seen_at or confirmed_at,
    )
    session.add(alert)
    session.flush()
    return alert


def _cycle(session: Session, start: datetime) -> IngestionCycle:
    cycle = IngestionCycle(
        source_key="fake",
        window_start=start,
        window_end=start + timedelta(minutes=10),
        started_at=start,
        status="succeeded",
    )
    session.add(cycle)
    session.flush()
    return cycle


def _evaluation(
    session: Session,
    string_id: uuid.UUID,
    observed_at: datetime | None,
) -> None:
    anchor = observed_at or _FIRST
    row = AnomalyEvaluation(
        string_id=string_id,
        cycle_id=_cycle(session, anchor).id,
        outcome="abnormal" if observed_at is not None else "ineligible",
        observed_at=observed_at,
        fingerprint="low_current" if observed_at is not None else None,
        evaluated_at=anchor,
    )
    session.add(row)
    session.flush()


def _stamp(session: Session, task_id: str, created_at: datetime) -> None:
    task = session.get(MaintenanceTask, uuid.UUID(task_id))
    assert task is not None
    task.created_at = created_at
    session.commit()


@pytest.mark.parametrize(
    "path",
    [
        f"{_PLANTS}/{_MISSING}/alerts",
        f"{_ALERTS}/{_MISSING}",
        f"{_PLANTS}/{_MISSING}/maintenance",
        f"{_MAINTENANCE}/{_MISSING}",
    ],
)
def test_reads_without_a_token_are_unauthenticated(
    client: TestClient, path: str
) -> None:
    response = client.get(path)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", f"{_ALERTS}/{_MISSING}/acknowledge", None),
        ("post", f"{_ALERTS}/{_MISSING}/resolve", {"note": "checked"}),
        (
            "post",
            _MAINTENANCE,
            {
                "title": "Inspect",
                "asset_type": "plant",
                "asset_id": str(_MISSING),
            },
        ),
        ("post", f"{_MAINTENANCE}/{_MISSING}/start", None),
        ("post", f"{_MAINTENANCE}/{_MISSING}/complete", {"note": "done"}),
        ("patch", f"{_STRINGS}/{_MISSING}", {"monitored": False}),
    ],
)
def test_writes_without_a_token_are_unauthenticated(
    client: TestClient,
    method: str,
    path: str,
    body: dict[str, object] | None,
) -> None:
    kwargs: dict[str, object] = {}
    if body is not None:
        kwargs["json"] = body
    response = client.request(method, path, **kwargs)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_bad_token_is_unauthenticated(client: TestClient) -> None:
    response = client.post(
        f"{_ALERTS}/{_MISSING}/acknowledge",
        headers={"Authorization": "Bearer not-a-token"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_unknown_resources_are_not_found(
    client: TestClient, headers: dict[str, str]
) -> None:
    alerts = client.get(f"{_PLANTS}/{_MISSING}/alerts", headers=headers)
    detail = client.get(f"{_ALERTS}/{_MISSING}", headers=headers)
    acknowledge = client.post(
        f"{_ALERTS}/{_MISSING}/acknowledge", headers=headers
    )
    maintenance = client.get(
        f"{_PLANTS}/{_MISSING}/maintenance", headers=headers
    )
    task = client.get(f"{_MAINTENANCE}/{_MISSING}", headers=headers)
    patched = client.patch(
        f"{_STRINGS}/{_MISSING}",
        json={"monitored": False},
        headers=headers,
    )

    for response in (alerts, detail, acknowledge, maintenance, task, patched):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"


def test_empty_plant_lists_are_empty_pages(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    application_session.commit()

    alerts = client.get(f"{_PLANTS}/{plant.id}/alerts", headers=headers)
    maintenance = client.get(
        f"{_PLANTS}/{plant.id}/maintenance", headers=headers
    )

    for response in (alerts, maintenance):
        assert response.status_code == 200
        body = response.json()
        assert body["items"] == []
        assert body["total"] == 0
        assert body["limit"] == 50
        assert body["offset"] == 0


def test_alerts_are_plant_scoped_filtered_and_newest_first(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    other = asset_factory.plant()
    solar_string = asset_factory.string(asset_factory.inverter(plant))
    elsewhere = asset_factory.string(asset_factory.inverter(other))
    newest = _alert(
        application_session,
        solar_string.id,
        fingerprint="low_current",
        status="open",
        severity="high",
        confirmed_at=_FIRST + timedelta(days=2),
    )
    middle = _alert(
        application_session,
        solar_string.id,
        fingerprint="zero_current",
        status="acknowledged",
        severity="medium",
        confirmed_at=_FIRST + timedelta(days=1),
    )
    oldest = _alert(
        application_session,
        solar_string.id,
        fingerprint="high_current",
        status="resolved",
        severity="low",
        confirmed_at=_FIRST,
    )
    _alert(
        application_session,
        elsewhere.id,
        fingerprint="low_current",
        status="open",
        severity="high",
        confirmed_at=_FIRST + timedelta(days=3),
    )
    application_session.commit()

    page = client.get(
        f"{_PLANTS}/{plant.id}/alerts",
        params={"limit": 1, "offset": 0},
        headers=headers,
    )
    assert page.status_code == 200
    body = page.json()
    assert body["total"] == 3
    assert body["limit"] == 1
    assert [row["id"] for row in body["items"]] == [str(newest.id)]

    rest = client.get(
        f"{_PLANTS}/{plant.id}/alerts",
        params={"limit": 2, "offset": 1},
        headers=headers,
    )
    assert [row["id"] for row in rest.json()["items"]] == [
        str(middle.id),
        str(oldest.id),
    ]

    opened = client.get(
        f"{_PLANTS}/{plant.id}/alerts",
        params={"status": "open"},
        headers=headers,
    )
    assert [row["id"] for row in opened.json()["items"]] == [str(newest.id)]

    high = client.get(
        f"{_PLANTS}/{plant.id}/alerts",
        params={"severity": "high"},
        headers=headers,
    )
    assert [row["id"] for row in high.json()["items"]] == [str(newest.id)]

    low = client.get(
        f"{_PLANTS}/{plant.id}/alerts",
        params={"severity": "low"},
        headers=headers,
    )
    assert [row["id"] for row in low.json()["items"]] == [str(oldest.id)]


def test_alert_detail_timeline_includes_the_closed_window(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    solar_string = asset_factory.string()
    other = asset_factory.string()
    alert = _alert(
        application_session,
        solar_string.id,
        fingerprint="low_current",
        status="open",
        severity="medium",
        confirmed_at=_FIRST + timedelta(days=6),
        first_detected_at=_FIRST,
        last_seen_at=_LAST,
    )
    _evaluation(application_session, solar_string.id, _FIRST - timedelta(days=1))
    _evaluation(application_session, solar_string.id, _FIRST)
    _evaluation(application_session, solar_string.id, _FIRST + timedelta(days=5))
    _evaluation(application_session, solar_string.id, _LAST)
    _evaluation(application_session, solar_string.id, _LAST + timedelta(days=1))
    _evaluation(application_session, solar_string.id, None)
    _evaluation(application_session, other.id, _FIRST)
    application_session.commit()

    response = client.get(f"{_ALERTS}/{alert.id}", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(alert.id)
    assert body["string_id"] == str(solar_string.id)
    assert [_instant(row["observed_at"]) for row in body["timeline"]] == [
        _FIRST,
        _FIRST + timedelta(days=5),
        _LAST,
    ]
    assert [row["string_id"] for row in body["timeline"]] == [
        str(solar_string.id)
    ] * 3


def test_acknowledge_then_a_second_acknowledge_conflicts(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    solar_string = asset_factory.string()
    alert = _alert(
        application_session,
        solar_string.id,
        fingerprint="low_current",
        status="open",
        severity="medium",
        confirmed_at=_FIRST,
    )
    application_session.commit()
    path = f"{_ALERTS}/{alert.id}/acknowledge"

    first = client.post(path, headers=headers)
    second = client.post(path, headers=headers)

    assert first.status_code == 200
    assert first.json()["status"] == "acknowledged"
    assert first.json()["acknowledged_by"] == str(_CALLER)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "invalid_transition"
    still = client.get(f"{_ALERTS}/{alert.id}", headers=headers)
    assert still.json()["status"] == "acknowledged"
    application_session.expire_all()
    audits = AuditRepository(application_session).list_by_resource(
        "alert", str(alert.id)
    )
    assert len(audits) == 1
    assert audits[0].action == "alert.acknowledge"
    assert audits[0].user_id == _CALLER
    assert audits[0].context_json == {
        "from_status": "open",
        "to_status": "acknowledged",
    }


def test_resolve_records_the_caller(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    solar_string = asset_factory.string()
    alert = _alert(
        application_session,
        solar_string.id,
        fingerprint="low_current",
        status="open",
        severity="high",
        confirmed_at=_FIRST,
    )
    application_session.commit()

    response = client.post(
        f"{_ALERTS}/{alert.id}/resolve",
        json={"note": "replaced the fuse"},
        headers=headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "resolved"
    assert body["resolved_by"] == str(_CALLER)
    assert body["resolution_note"] == "replaced the fuse"
    application_session.expire_all()
    audits = AuditRepository(application_session).list_by_resource(
        "alert", str(alert.id)
    )
    assert len(audits) == 1
    assert audits[0].action == "alert.resolve"
    assert audits[0].user_id == _CALLER
    assert audits[0].context_json["note"] == "replaced the fuse"


@pytest.mark.parametrize("note", ["", "   "])
def test_blank_resolve_note_is_rejected(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
    note: str,
) -> None:
    solar_string = asset_factory.string()
    alert = _alert(
        application_session,
        solar_string.id,
        fingerprint="low_current",
        status="open",
        severity="medium",
        confirmed_at=_FIRST,
    )
    application_session.commit()

    response = client.post(
        f"{_ALERTS}/{alert.id}/resolve",
        json={"note": note},
        headers=headers,
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    still = client.get(f"{_ALERTS}/{alert.id}", headers=headers)
    assert still.json()["status"] == "open"
    application_session.expire_all()
    assert (
        AuditRepository(application_session).list_by_resource(
            "alert", str(alert.id)
        )
        == []
    )


def test_maintenance_from_alert_and_asset_then_start_and_complete(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    solar_string = asset_factory.string(inverter)
    alert = _alert(
        application_session,
        solar_string.id,
        fingerprint="low_current",
        status="open",
        severity="medium",
        confirmed_at=_FIRST,
    )
    application_session.commit()

    created = client.post(
        _MAINTENANCE,
        json={"alert_id": str(alert.id), "title": "Inspect string"},
        headers=headers,
    )
    assert created.status_code == 200
    task = created.json()
    assert task["alert_id"] == str(alert.id)
    assert task["asset_type"] == "string"
    assert task["asset_id"] == str(solar_string.id)
    assert task["status"] == "open"
    task_id = task["id"]

    from_asset = client.post(
        _MAINTENANCE,
        json={
            "asset_type": "inverter",
            "asset_id": str(inverter.id),
            "title": "Inspect inverter",
            "description": "thermal",
            "due_date": "2026-11-03",
        },
        headers=headers,
    )
    assert from_asset.status_code == 200
    asset_body = from_asset.json()
    assert asset_body["alert_id"] is None
    assert asset_body["asset_type"] == "inverter"
    assert asset_body["asset_id"] == str(inverter.id)
    assert asset_body["description"] == "thermal"
    assert asset_body["due_date"] == "2026-11-03"
    assert task["due_date"] is None

    started = client.post(f"{_MAINTENANCE}/{task_id}/start", headers=headers)
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"

    completed = client.post(
        f"{_MAINTENANCE}/{task_id}/complete",
        json={"note": "tightened the lug"},
        headers=headers,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["completion_note"] == "tightened the lug"

    fetched = client.get(f"{_MAINTENANCE}/{task_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "completed"

    application_session.expire_all()
    audits = AuditRepository(application_session).list_by_resource(
        "maintenance_task", task_id
    )
    assert [row.action for row in audits] == [
        "maintenance.create",
        "maintenance.start",
        "maintenance.complete",
    ]
    assert {row.user_id for row in audits} == {_CALLER}


@pytest.mark.parametrize(
    "body",
    [
        {"title": "Missing target"},
        {
            "title": "Both targets",
            "alert_id": str(_MISSING),
            "asset_type": "plant",
            "asset_id": str(_MISSING),
        },
    ],
)
def test_maintenance_body_must_name_one_target(
    client: TestClient, headers: dict[str, str], body: dict[str, object]
) -> None:
    response = client.post(_MAINTENANCE, json=body, headers=headers)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_blank_completion_note_is_rejected(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    application_session.commit()
    created = client.post(
        _MAINTENANCE,
        json={
            "asset_type": "plant",
            "asset_id": str(plant.id),
            "title": "Walkdown",
        },
        headers=headers,
    )
    task_id = created.json()["id"]

    response = client.post(
        f"{_MAINTENANCE}/{task_id}/complete",
        json={"note": "   "},
        headers=headers,
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    still = client.get(f"{_MAINTENANCE}/{task_id}", headers=headers)
    assert still.json()["status"] == "open"


def test_plant_maintenance_includes_only_that_plants_assets(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    other = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    solar_string = asset_factory.string(inverter)
    panel = asset_factory.panel(solar_string)
    other_string = asset_factory.string(asset_factory.inverter(other))
    other_panel = asset_factory.panel(other_string)
    alert = _alert(
        application_session,
        solar_string.id,
        fingerprint="low_current",
        status="open",
        severity="medium",
        confirmed_at=_FIRST,
    )
    application_session.commit()

    def create(body: dict[str, object]) -> str:
        response = client.post(_MAINTENANCE, json=body, headers=headers)
        assert response.status_code == 200
        return response.json()["id"]

    string_task = create({"alert_id": str(alert.id), "title": "String"})
    inverter_task = create(
        {
            "asset_type": "inverter",
            "asset_id": str(inverter.id),
            "title": "Inverter",
        }
    )
    plant_task = create(
        {"asset_type": "plant", "asset_id": str(plant.id), "title": "Plant"}
    )
    panel_task = create(
        {"asset_type": "panel", "asset_id": str(panel.id), "title": "Panel"}
    )
    other_string_task = create(
        {
            "asset_type": "string",
            "asset_id": str(other_string.id),
            "title": "Other string",
        }
    )
    other_panel_task = create(
        {
            "asset_type": "panel",
            "asset_id": str(other_panel.id),
            "title": "Other panel",
        }
    )
    _stamp(application_session, string_task, datetime(2026, 1, 1, tzinfo=UTC))
    _stamp(application_session, inverter_task, datetime(2026, 1, 2, tzinfo=UTC))
    _stamp(application_session, plant_task, datetime(2026, 1, 3, tzinfo=UTC))
    _stamp(application_session, panel_task, datetime(2026, 1, 4, tzinfo=UTC))
    _stamp(application_session, other_string_task, datetime(2026, 1, 5, tzinfo=UTC))
    _stamp(application_session, other_panel_task, datetime(2026, 1, 6, tzinfo=UTC))

    listed = client.get(f"{_PLANTS}/{plant.id}/maintenance", headers=headers)
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] == 4
    assert [row["id"] for row in body["items"]] == [
        panel_task,
        plant_task,
        inverter_task,
        string_task,
    ]

    opened = client.get(
        f"{_PLANTS}/{plant.id}/maintenance",
        params={"status": "open"},
        headers=headers,
    )
    assert opened.json()["total"] == 4
    completed = client.get(
        f"{_PLANTS}/{plant.id}/maintenance",
        params={"status": "completed"},
        headers=headers,
    )
    assert completed.json()["items"] == []
    assert completed.json()["total"] == 0

    elsewhere = client.get(f"{_PLANTS}/{other.id}/maintenance", headers=headers)
    assert [row["id"] for row in elsewhere.json()["items"]] == [
        other_panel_task,
        other_string_task,
    ]


def test_monitored_toggle_persists_and_is_audited(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    solar_string = asset_factory.string(monitored=True)
    string_id = solar_string.id
    application_session.commit()

    response = client.patch(
        f"{_STRINGS}/{string_id}",
        json={"monitored": False},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["monitored"] is False
    assert response.json()["id"] == str(string_id)
    fetched = client.get(f"{_STRINGS}/{string_id}", headers=headers)
    assert fetched.json()["monitored"] is False
    application_session.expire_all()
    stored = application_session.get(SolarString, string_id)
    assert stored is not None and stored.monitored is False
    audits = AuditRepository(application_session).list_by_resource(
        "string", str(string_id)
    )
    assert len(audits) == 1
    assert audits[0].action == "string.monitored"
    assert audits[0].user_id == _CALLER
    assert audits[0].context_json == {"from_value": True, "to_value": False}
