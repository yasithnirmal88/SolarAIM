"""Confirm a source identity without changing the asset."""

import os
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cli.catalog import MASTER_USERNAME, user_id
from app.core.config import Settings, get_settings
from app.main import create_app
from app.models.application.assets import AssetSourceMapping, Plant
from app.models.application.user import User
from app.repositories.users import UserRepository
from app.services.auth.service import hash_password
from tests.accounts import assign_role
from tests.conftest import AssetFactory

_PATH = "/api/v1/operations/asset-mappings"
_PLANT_CODE = "vallibel-dolahena-plant-1"
_MISSING = "00000000-0000-0000-0000-000000000001"


def _app_settings() -> Settings:
    return get_settings().model_copy(update={"source_adapter": "fake"})


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(settings=_app_settings())) as test_client:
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


def _plant(factory: AssetFactory) -> Plant:
    return factory.plant(
        code=_PLANT_CODE,
        name="Vallibel Dolahena - Plant 1",
        source_key="mock",
        source_asset_id="mock-plant",
    )


def _body(asset_id: uuid.UUID, source_asset_id: str) -> dict[str, str]:
    return {
        "asset_type": "plant",
        "asset_id": str(asset_id),
        "source_key": "fake",
        "source_asset_id": source_asset_id,
    }


def test_missing_token_is_unauthenticated(client: TestClient) -> None:
    listed = client.get(_PATH)
    confirmed = client.post(_PATH, json=_body(uuid.uuid4(), "NB-PLANT"))

    assert listed.status_code == 401
    assert listed.json()["error"]["code"] == "unauthenticated"
    assert confirmed.status_code == 401
    assert confirmed.json()["error"]["code"] == "unauthenticated"


def test_get_returns_a_proposal_without_inserting(
    client: TestClient,
    headers: dict[str, str],
    application_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = _plant(asset_factory)
    application_session.commit()

    response = client.get(_PATH, headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "confirmed": [],
        "proposed": [
            {
                "asset_type": "plant",
                "asset_id": str(plant.id),
                "source_key": "fake",
                "source_asset_id": _PLANT_CODE,
                "code": _PLANT_CODE,
            }
        ],
    }
    application_session.expire_all()
    assert _count(application_session) == 0


def test_post_persists_the_mapping_and_leaves_the_asset(
    client: TestClient,
    headers: dict[str, str],
    application_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = _plant(asset_factory)
    application_session.commit()

    response = client.post(
        _PATH, headers=headers, json=_body(plant.id, _PLANT_CODE)
    )

    assert response.status_code == 200
    body = response.json()
    assert body["asset_type"] == "plant"
    assert body["asset_id"] == str(plant.id)
    assert body["source_key"] == "fake"
    assert body["source_asset_id"] == _PLANT_CODE
    assert body["confirmed_at"]
    application_session.expire_all()
    stored = application_session.scalar(select(AssetSourceMapping))
    assert stored is not None
    assert stored.id == uuid.UUID(body["id"])
    assert stored.asset_id == plant.id
    assert stored.source_key == "fake"
    assert stored.source_asset_id == _PLANT_CODE
    assert stored.confirmed_at.tzinfo is not None
    reloaded = application_session.get(Plant, plant.id)
    assert reloaded is not None
    assert reloaded.id == plant.id
    assert reloaded.source_key == "mock"
    assert reloaded.source_asset_id == "mock-plant"
    assert reloaded.code == _PLANT_CODE


def test_second_post_for_the_same_asset_and_source_key_conflicts(
    client: TestClient,
    headers: dict[str, str],
    application_session: Session,
    asset_factory: AssetFactory,
) -> None:
    plant = _plant(asset_factory)
    application_session.commit()
    first = client.post(
        _PATH, headers=headers, json=_body(plant.id, _PLANT_CODE)
    )
    assert first.status_code == 200

    second = client.post(
        _PATH, headers=headers, json=_body(plant.id, "other-source-id")
    )

    assert second.status_code == 409
    assert second.json()["error"]["code"] == "conflict"
    application_session.expire_all()
    assert _count(application_session) == 1


def test_unknown_asset_is_not_found(
    client: TestClient,
    headers: dict[str, str],
    application_session: Session,
) -> None:
    response = client.post(
        _PATH,
        headers=headers,
        json=_body(uuid.UUID(_MISSING), "NB-MISSING"),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    application_session.expire_all()
    assert _count(application_session) == 0


def _count(session: Session) -> int:
    counted = session.scalar(
        select(func.count()).select_from(AssetSourceMapping)
    )
    return int(counted or 0)
