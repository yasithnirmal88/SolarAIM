import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME, user_id
from app.main import create_app
from app.models.application.anomaly import (
    AnomalyConfirmationState,
    AnomalyEvaluation,
)
from app.models.application.baseline import BaselineProfile
from app.models.application.ingestion import IngestionCycle
from app.models.application.user import User
from app.repositories.users import UserRepository
from app.services.auth.service import hash_password
from tests.accounts import assign_role
from tests.conftest import AssetFactory

_PLANTS = "/api/v1/plants"
_STRINGS = "/api/v1/strings"
_CYCLES = "/api/v1/cycles"
_MISSING = uuid.UUID("00000000-0000-0000-0000-000000000001")
_RANGE = {
    "from": "2026-01-15T00:00:00+00:00",
    "to": "2026-01-16T00:00:00+00:00",
}
_START = datetime(2026, 1, 15, tzinfo=UTC)
_END = datetime(2026, 1, 16, tzinfo=UTC)
_CELL_KEYS = {
    "string_id",
    "irradiance_bucket",
    "hour_of_day_local",
    "month",
    "version",
    "expected_current_a",
    "p10_current_a",
    "p90_current_a",
    "sample_count",
}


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
            id=user_id(MASTER_USERNAME),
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


def _cycle(
    session: Session,
    source_key: str,
    window_start: datetime,
    status: str = "succeeded",
) -> IngestionCycle:
    cycle = IngestionCycle(
        source_key=source_key,
        window_start=window_start,
        window_end=window_start + timedelta(minutes=10),
        started_at=window_start,
        finished_at=window_start + timedelta(minutes=1),
        status=status,
        readings_received=4,
        readings_stored=3,
        readings_rejected=1,
        error_summary="one reject" if status == "partial" else None,
    )
    session.add(cycle)
    session.flush()
    return cycle


def _evaluation(
    session: Session,
    string_id: uuid.UUID,
    cycle_id: uuid.UUID,
    outcome: str,
    observed_at: datetime | None,
    **extra: object,
) -> AnomalyEvaluation:
    row = AnomalyEvaluation(
        string_id=string_id,
        cycle_id=cycle_id,
        outcome=outcome,
        observed_at=observed_at,
        evaluated_at=observed_at or _START,
        **extra,
    )
    session.add(row)
    session.flush()
    return row


def _state(
    session: Session,
    string_id: uuid.UUID,
    fingerprint: str,
    state: str,
    *,
    count: int,
    cycle_id: uuid.UUID | None,
    updated_at: datetime,
) -> None:
    session.add(
        AnomalyConfirmationState(
            string_id=string_id,
            fingerprint=fingerprint,
            state=state,
            consecutive_count=count,
            last_abnormal_cycle_id=cycle_id,
            updated_at=updated_at,
        )
    )


def _cell(
    session: Session,
    string_id: uuid.UUID,
    *,
    version: int,
    month: int,
    hour: int,
    bucket: int,
    expected: float,
    effective: bool,
) -> None:
    session.add(
        BaselineProfile(
            string_id=string_id,
            irradiance_bucket=bucket,
            hour_of_day_local=hour,
            month=month,
            version=version,
            expected_current_a=expected,
            p10_current_a=expected - 1,
            p90_current_a=expected + 1,
            sample_count=12,
            built_from_start=_START - timedelta(days=30),
            built_from_end=_START,
            built_at=_START,
            effective=effective,
        )
    )


@pytest.mark.parametrize(
    "path",
    [
        f"{_PLANTS}/{_MISSING}/cycles",
        f"{_CYCLES}/{_MISSING}",
        f"{_CYCLES}/{_MISSING}/evaluations",
        f"{_PLANTS}/{_MISSING}/flags",
        f"{_STRINGS}/{_MISSING}/evaluations",
        f"{_STRINGS}/{_MISSING}/baselines",
    ],
)
def test_missing_token_is_unauthenticated(client: TestClient, path: str) -> None:
    response = client.get(path, params=_RANGE)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_bad_token_is_unauthenticated(client: TestClient) -> None:
    response = client.get(
        f"{_CYCLES}/{_MISSING}",
        headers={"Authorization": "Bearer not-a-token"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_cycles_filter_by_status_and_paginate(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant(code="plant-main", source_key="fake")
    bare = asset_factory.plant(code="plant-bare")
    oldest = _cycle(
        application_session, "fake", datetime(2026, 1, 15, 10, 0, tzinfo=UTC)
    )
    failed = _cycle(
        application_session,
        "fake",
        datetime(2026, 1, 15, 10, 10, tzinfo=UTC),
        status="failed",
    )
    newest = _cycle(
        application_session, "fake", datetime(2026, 1, 15, 10, 20, tzinfo=UTC)
    )
    _cycle(
        application_session, "other", datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
    )
    application_session.commit()

    page = client.get(
        f"{_PLANTS}/{plant.id}/cycles",
        params={"limit": 2, "offset": 0},
        headers=headers,
    )
    assert page.status_code == 200
    body = page.json()
    assert body["total"] == 3
    assert body["limit"] == 2
    assert body["offset"] == 0
    assert [row["id"] for row in body["items"]] == [str(newest.id), str(failed.id)]
    assert body["items"][0]["status"] == "succeeded"
    assert body["items"][1]["status"] == "failed"
    assert _instant(body["items"][0]["window_start"]) == newest.window_start
    assert body["items"][0]["readings_received"] == 4
    assert body["items"][0]["readings_stored"] == 3
    assert body["items"][0]["readings_rejected"] == 1

    rest = client.get(
        f"{_PLANTS}/{plant.id}/cycles",
        params={"limit": 2, "offset": 2},
        headers=headers,
    )
    assert [row["id"] for row in rest.json()["items"]] == [str(oldest.id)]
    assert rest.json()["total"] == 3

    succeeded = client.get(
        f"{_PLANTS}/{plant.id}/cycles",
        params={"status": "succeeded"},
        headers=headers,
    )
    succeeded_body = succeeded.json()
    assert succeeded_body["total"] == 2
    assert succeeded_body["limit"] == 50
    assert [row["id"] for row in succeeded_body["items"]] == [
        str(newest.id),
        str(oldest.id),
    ]
    assert {row["status"] for row in succeeded_body["items"]} == {"succeeded"}

    failed_only = client.get(
        f"{_PLANTS}/{plant.id}/cycles",
        params={"status": "failed"},
        headers=headers,
    )
    assert [row["id"] for row in failed_only.json()["items"]] == [str(failed.id)]
    assert failed_only.json()["total"] == 1

    blank = client.get(
        f"{_PLANTS}/{plant.id}/cycles",
        params={"status": "  "},
        headers=headers,
    )
    assert blank.json()["total"] == 3

    too_many = client.get(
        f"{_PLANTS}/{plant.id}/cycles",
        params={"limit": 201},
        headers=headers,
    )
    assert too_many.status_code == 400
    assert too_many.json()["error"]["code"] == "validation_error"

    bare_page = client.get(f"{_PLANTS}/{bare.id}/cycles", headers=headers)
    assert bare_page.status_code == 200
    assert bare_page.json() == {
        "items": [],
        "total": 0,
        "limit": 50,
        "offset": 0,
    }


def test_cycle_detail_counts_outcomes(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant(source_key="fake")
    inverter = asset_factory.inverter(plant)
    first = asset_factory.string(inverter, code="pv-a")
    second = asset_factory.string(inverter, code="pv-b")
    third = asset_factory.string(inverter, code="pv-c")
    window = datetime(2026, 1, 15, 10, 0, tzinfo=UTC)
    cycle = _cycle(application_session, "fake", window, status="partial")
    other = _cycle(
        application_session, "fake", window + timedelta(minutes=10)
    )
    empty = _cycle(
        application_session, "fake", window + timedelta(minutes=20)
    )
    earlier = window + timedelta(minutes=2)
    later = window + timedelta(minutes=6)
    _evaluation(
        application_session,
        second.id,
        cycle.id,
        "abnormal",
        later,
        actual_current_a=1.5,
        expected_current_a=8.0,
        deviation_ratio=0.1875,
        irradiance_w_m2=500.0,
        baseline_level="string",
        baseline_confidence="high",
        fingerprint="low_current",
        severity="high",
        context_json={
            "transitions": [
                {
                    "fingerprint": "low_current",
                    "from_state": "none",
                    "to_state": "potential",
                    "consecutive_count": 1,
                }
            ]
        },
    )
    _evaluation(
        application_session, first.id, cycle.id, "normal", earlier
    )
    _evaluation(
        application_session,
        third.id,
        cycle.id,
        "ineligible",
        None,
        ineligibility_reason="night",
    )
    _evaluation(
        application_session,
        first.id,
        other.id,
        "abnormal",
        later,
        fingerprint="high_current",
        severity="low",
    )
    application_session.commit()

    detail = client.get(f"{_CYCLES}/{cycle.id}", headers=headers)
    assert detail.status_code == 200
    body = detail.json()
    assert body["id"] == str(cycle.id)
    assert body["status"] == "partial"
    assert body["source_key"] == "fake"
    assert body["error_summary"] == "one reject"
    assert _instant(body["window_start"]) == window
    assert _instant(body["window_end"]) == window + timedelta(minutes=10)
    assert body["evaluation_counts"] == {
        "normal": 1,
        "abnormal": 1,
        "ineligible": 1,
    }

    listed = client.get(f"{_CYCLES}/{cycle.id}/evaluations", headers=headers)
    assert listed.status_code == 200
    page = listed.json()
    assert page["total"] == 3
    assert page["limit"] == 3
    assert page["offset"] == 0
    assert [row["outcome"] for row in page["items"]] == [
        "normal",
        "abnormal",
        "ineligible",
    ]
    assert [row["string_id"] for row in page["items"]] == [
        str(first.id),
        str(second.id),
        str(third.id),
    ]
    abnormal = page["items"][1]
    assert abnormal["fingerprint"] == "low_current"
    assert abnormal["actual_current_a"] == 1.5
    assert abnormal["expected_current_a"] == 8.0
    assert abnormal["context_json"]["transitions"][0]["to_state"] == "potential"
    assert page["items"][2]["observed_at"] is None
    assert page["items"][2]["ineligibility_reason"] == "night"

    quiet = client.get(f"{_CYCLES}/{empty.id}", headers=headers)
    assert quiet.json()["evaluation_counts"] == {
        "normal": 0,
        "abnormal": 0,
        "ineligible": 0,
    }
    empty_list = client.get(
        f"{_CYCLES}/{empty.id}/evaluations", headers=headers
    )
    assert empty_list.json() == {
        "items": [],
        "total": 0,
        "limit": 0,
        "offset": 0,
    }


def test_evaluation_time_filter_is_half_open(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    solar_string = asset_factory.string(inverter, code="pv-a")
    other = asset_factory.string(inverter, code="pv-b")
    included = (_START, _START + timedelta(hours=1))
    outside = (_START - timedelta(minutes=5), _END)
    stamps = (*included, *outside)
    cycles = [
        _cycle(application_session, "fake", stamp) for stamp in stamps
    ]
    for stamp, cycle in zip(included, cycles[:2], strict=True):
        _evaluation(
            application_session,
            solar_string.id,
            cycle.id,
            "abnormal" if stamp != _START else "normal",
            stamp,
        )
    _evaluation(
        application_session, solar_string.id, cycles[2].id, "normal", outside[0]
    )
    _evaluation(
        application_session, solar_string.id, cycles[3].id, "normal", outside[1]
    )
    _evaluation(
        application_session, other.id, cycles[0].id, "abnormal", _START,
        fingerprint="low_current",
        severity="medium",
    )
    application_session.commit()
    params = {"from": _START.isoformat(), "to": _END.isoformat()}

    response = client.get(
        f"{_STRINGS}/{solar_string.id}/evaluations",
        params=params,
        headers=headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert [_instant(row["observed_at"]) for row in body["items"]] == list(
        included
    )
    assert [row["outcome"] for row in body["items"]] == ["normal", "abnormal"]
    assert body["total"] == 2
    assert body["limit"] == 2
    assert body["offset"] == 0


def test_evaluation_range_longer_than_seven_days_is_rejected(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    solar_string = asset_factory.string()
    application_session.commit()
    start = datetime(2026, 1, 1, tzinfo=UTC)
    exact = {
        "from": start.isoformat(),
        "to": (start + timedelta(days=7)).isoformat(),
    }
    longer = {
        "from": start.isoformat(),
        "to": (start + timedelta(days=7, seconds=1)).isoformat(),
    }
    path = f"{_STRINGS}/{solar_string.id}/evaluations"

    rejected = client.get(path, params=longer, headers=headers)
    assert rejected.status_code == 400
    assert rejected.json()["error"]["code"] == "validation_error"
    assert rejected.json()["error"]["message"] == "range longer than 7 days"
    allowed = client.get(path, params=exact, headers=headers)
    assert allowed.status_code == 200
    assert allowed.json() == {
        "items": [],
        "total": 0,
        "limit": 0,
        "offset": 0,
    }


def test_naive_evaluation_from_is_rejected(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    solar_string = asset_factory.string()
    application_session.commit()

    response = client.get(
        f"{_STRINGS}/{solar_string.id}/evaluations",
        params={"from": "2026-01-15T00:00:00", "to": _END.isoformat()},
        headers=headers,
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_flags_are_potential_only(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    other = asset_factory.plant()
    inverter = asset_factory.inverter(plant)
    first = asset_factory.string(inverter, code="pv-a")
    second = asset_factory.string(inverter, code="pv-b")
    foreign = asset_factory.string(asset_factory.inverter(other))
    cycle = _cycle(application_session, "fake", _START)
    newer = datetime(2026, 1, 15, 2, tzinfo=UTC)
    older = datetime(2026, 1, 15, 1, tzinfo=UTC)
    _state(
        application_session,
        first.id,
        "low_current",
        "potential",
        count=1,
        cycle_id=cycle.id,
        updated_at=newer,
    )
    _state(
        application_session,
        second.id,
        "high_current",
        "potential",
        count=2,
        cycle_id=cycle.id,
        updated_at=older,
    )
    _state(
        application_session,
        first.id,
        "zero_current",
        "confirmed",
        count=2,
        cycle_id=cycle.id,
        updated_at=newer + timedelta(hours=1),
    )
    _state(
        application_session,
        second.id,
        "zero_current",
        "none",
        count=0,
        cycle_id=None,
        updated_at=newer,
    )
    _state(
        application_session,
        foreign.id,
        "low_current",
        "potential",
        count=1,
        cycle_id=cycle.id,
        updated_at=newer + timedelta(hours=2),
    )
    application_session.commit()

    page = client.get(
        f"{_PLANTS}/{plant.id}/flags",
        params={"limit": 1, "offset": 0},
        headers=headers,
    )
    assert page.status_code == 200
    body = page.json()
    assert body["total"] == 2
    assert body["limit"] == 1
    assert body["offset"] == 0
    assert body["items"] == [
        {
            "string_id": str(first.id),
            "fingerprint": "low_current",
            "consecutive_count": 1,
            "last_abnormal_cycle_id": str(cycle.id),
            "window_start": "2026-01-15T00:00:00Z",
            "window_end": "2026-01-15T00:10:00Z",
        }
    ]

    rest = client.get(
        f"{_PLANTS}/{plant.id}/flags",
        params={"limit": 1, "offset": 1},
        headers=headers,
    )
    assert rest.json()["items"] == [
        {
            "string_id": str(second.id),
            "fingerprint": "high_current",
            "consecutive_count": 2,
            "last_abnormal_cycle_id": str(cycle.id),
            "window_start": "2026-01-15T00:00:00Z",
            "window_end": "2026-01-15T00:10:00Z",
        }
    ]
    assert rest.json()["total"] == 2


def test_flags_are_empty_when_every_state_is_none(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    solar_string = asset_factory.string(asset_factory.inverter(plant))
    _state(
        application_session,
        solar_string.id,
        "low_current",
        "none",
        count=0,
        cycle_id=None,
        updated_at=_START,
    )
    _state(
        application_session,
        solar_string.id,
        "high_current",
        "none",
        count=0,
        cycle_id=None,
        updated_at=_START,
    )
    application_session.commit()

    response = client.get(f"{_PLANTS}/{plant.id}/flags", headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "total": 0,
        "limit": 50,
        "offset": 0,
    }


def test_flag_window_is_null_without_a_cycle(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    plant = asset_factory.plant()
    solar_string = asset_factory.string(asset_factory.inverter(plant))
    _state(
        application_session,
        solar_string.id,
        "low_current",
        "potential",
        count=1,
        cycle_id=None,
        updated_at=_START,
    )
    application_session.commit()

    response = client.get(f"{_PLANTS}/{plant.id}/flags", headers=headers)

    assert response.status_code == 200
    assert response.json()["items"] == [
        {
            "string_id": str(solar_string.id),
            "fingerprint": "low_current",
            "consecutive_count": 1,
            "last_abnormal_cycle_id": None,
            "window_start": None,
            "window_end": None,
        }
    ]


def test_baselines_default_to_the_effective_version(
    application_session: Session,
    asset_factory: AssetFactory,
    client: TestClient,
    headers: dict[str, str],
) -> None:
    solar_string = asset_factory.string()
    quiet = asset_factory.string()
    _cell(
        application_session,
        solar_string.id,
        version=1,
        month=1,
        hour=10,
        bucket=400,
        expected=1.0,
        effective=False,
    )
    _cell(
        application_session,
        solar_string.id,
        version=2,
        month=2,
        hour=8,
        bucket=100,
        expected=3.0,
        effective=True,
    )
    _cell(
        application_session,
        solar_string.id,
        version=2,
        month=1,
        hour=9,
        bucket=500,
        expected=2.0,
        effective=True,
    )
    _cell(
        application_session,
        quiet.id,
        version=1,
        month=1,
        hour=10,
        bucket=400,
        expected=4.0,
        effective=False,
    )
    application_session.commit()

    current = client.get(
        f"{_STRINGS}/{solar_string.id}/baselines", headers=headers
    )
    assert current.status_code == 200
    cells = current.json()
    assert [row["expected_current_a"] for row in cells] == [2.0, 3.0]
    assert [row["version"] for row in cells] == [2, 2]
    assert cells[0]["irradiance_bucket"] == 500
    assert cells[0]["hour_of_day_local"] == 9
    assert cells[0]["month"] == 1
    assert cells[0]["p10_current_a"] == 1.0
    assert cells[0]["p90_current_a"] == 3.0
    assert cells[0]["sample_count"] == 12
    assert set(cells[0]) == _CELL_KEYS

    previous = client.get(
        f"{_STRINGS}/{solar_string.id}/baselines",
        params={"version": 1},
        headers=headers,
    )
    assert [row["expected_current_a"] for row in previous.json()] == [1.0]
    assert previous.json()[0]["version"] == 1

    missing_version = client.get(
        f"{_STRINGS}/{solar_string.id}/baselines",
        params={"version": 9},
        headers=headers,
    )
    assert missing_version.status_code == 200
    assert missing_version.json() == []

    no_effective = client.get(
        f"{_STRINGS}/{quiet.id}/baselines", headers=headers
    )
    assert no_effective.status_code == 200
    assert no_effective.json() == []


@pytest.mark.parametrize(
    ("path", "params"),
    [
        (f"{_PLANTS}/{_MISSING}/cycles", None),
        (f"{_CYCLES}/{_MISSING}", None),
        (f"{_CYCLES}/{_MISSING}/evaluations", None),
        (f"{_PLANTS}/{_MISSING}/flags", None),
        (f"{_STRINGS}/{_MISSING}/evaluations", _RANGE),
        (f"{_STRINGS}/{_MISSING}/baselines", None),
    ],
)
def test_unknown_cycle_or_asset_is_not_found(
    client: TestClient,
    headers: dict[str, str],
    path: str,
    params: dict[str, str] | None,
) -> None:
    response = client.get(path, params=params, headers=headers)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
