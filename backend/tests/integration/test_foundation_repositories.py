import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.application.assets import Inverter, Panel, Plant, SolarString
from app.models.application.audit import AuditRecord
from app.models.application.configuration import SystemConfiguration
from app.models.application.user import User
from app.repositories.assets import AssetRepository
from app.repositories.audit import AuditRepository
from app.repositories.base import RepositoryError
from app.repositories.configuration import ConfigurationRepository
from app.repositories.users import UserRepository


def _plant(code: str = "dolahena") -> Plant:
    return Plant(
        code=code,
        name="Vallibel Dolahena - Plant 1",
        timezone="Asia/Colombo",
        active=True,
        source_key="mock",
        source_asset_id=code,
    )


def _inverter(plant_id: uuid.UUID, code: str = "mdb1-inverter-01") -> Inverter:
    return Inverter(
        plant_id=plant_id,
        code=code,
        name=code,
        logger_code="mdb1",
        active=True,
        source_key="mock",
        source_asset_id=code,
    )


def _string(inverter_id: uuid.UUID, code: str = "pv01") -> SolarString:
    return SolarString(
        inverter_id=inverter_id,
        code=code,
        name=code,
        input_index=1,
        mppt_group=1,
        monitored=True,
        active=True,
        source_key="mock",
        source_asset_id=code,
    )


def _panel(string_id: uuid.UUID, code: str = "p1", position: int = 1) -> Panel:
    return Panel(
        string_id=string_id,
        code=code,
        position=position,
        active=True,
    )


def _user(username: str = "master", email: str | None = "master@example.com") -> User:
    return User(
        username=username,
        email=email,
        password_hash="stored-hash",
        active=True,
    )


def _audit(
    action: str,
    resource_id: str,
    occurred_at: datetime,
    user_id: uuid.UUID | None = None,
) -> AuditRecord:
    return AuditRecord(
        user_id=user_id,
        action=action,
        resource_type="plant",
        resource_id=resource_id,
        occurred_at=occurred_at,
        context_json={"code": resource_id},
    )


def test_hierarchy_crud_and_source_lookup(application_session: Session) -> None:
    repo = AssetRepository(application_session)
    plant = repo.add_plant(_plant())
    inverter = repo.add_inverter(_inverter(plant.id))
    solar_string = repo.add_string(_string(inverter.id))
    panel = repo.add_panel(_panel(solar_string.id))

    assert repo.get_plant(plant.id) is plant
    assert repo.get_plant_by_code("dolahena") is plant
    assert repo.get_plant_by_source("mock", "dolahena") is plant
    assert repo.list_plants() == [plant]

    assert repo.get_inverter(inverter.id) is inverter
    assert repo.get_inverter_by_code(plant.id, "mdb1-inverter-01") is inverter
    assert repo.get_inverter_by_source("mock", "mdb1-inverter-01") is inverter
    assert repo.list_inverters(plant.id) == [inverter]

    assert repo.get_string(solar_string.id) is solar_string
    assert repo.get_string_by_code(inverter.id, "pv01") is solar_string
    assert repo.get_string_by_source("mock", "pv01") is solar_string
    assert repo.list_strings(inverter.id) == [solar_string]

    assert repo.get_panel(panel.id) is panel
    assert repo.get_panel_by_code(solar_string.id, "p1") is panel
    assert repo.list_panels(solar_string.id) == [panel]

    assert repo.set_plant_active(plant.id, False).active is False
    assert repo.set_inverter_active(inverter.id, False).active is False
    assert repo.set_string_active(solar_string.id, False).active is False
    assert repo.set_panel_active(panel.id, False).active is False
    assert repo.get_plant(plant.id) is not None
    assert repo.get_plant(plant.id).active is False


def test_same_code_is_allowed_under_different_parents(
    application_session: Session,
) -> None:
    repo = AssetRepository(application_session)
    first_plant = repo.add_plant(_plant("plant-a"))
    second_plant = repo.add_plant(_plant("plant-b"))
    first = repo.add_inverter(_inverter(first_plant.id, "inv-01"))
    second = _inverter(second_plant.id, "inv-01")
    second.source_asset_id = "inv-01-b"
    added = repo.add_inverter(second)

    assert repo.get_inverter_by_code(second_plant.id, "inv-01") is added
    assert added.id != first.id
    assert [plant.code for plant in repo.list_plants()] == ["plant-a", "plant-b"]


def test_duplicate_codes_are_rejected(application_session: Session) -> None:
    repo = AssetRepository(application_session)
    plant = repo.add_plant(_plant("plant-a"))
    duplicate_plant = _plant("plant-a")
    duplicate_plant.source_asset_id = "plant-a-other"
    with pytest.raises(RepositoryError, match="duplicate plant code"):
        repo.add_plant(duplicate_plant)

    inverter = repo.add_inverter(_inverter(plant.id, "inv-01"))
    duplicate_inverter = _inverter(plant.id, "inv-01")
    duplicate_inverter.source_asset_id = "inv-01-other"
    with pytest.raises(RepositoryError, match="duplicate inverter code"):
        repo.add_inverter(duplicate_inverter)

    solar_string = repo.add_string(_string(inverter.id, "pv01"))
    duplicate_string = _string(inverter.id, "pv01")
    duplicate_string.source_asset_id = "pv01-other"
    with pytest.raises(RepositoryError, match="duplicate string code"):
        repo.add_string(duplicate_string)

    repo.add_panel(_panel(solar_string.id, "p1", 1))
    with pytest.raises(RepositoryError, match="duplicate panel code"):
        repo.add_panel(_panel(solar_string.id, "p1", 2))
    with pytest.raises(RepositoryError, match="duplicate panel position"):
        repo.add_panel(_panel(solar_string.id, "p2", 1))

    assert repo.get_plant_by_code("plant-a") is plant


def test_duplicate_source_mapping_is_rejected(application_session: Session) -> None:
    repo = AssetRepository(application_session)
    repo.add_plant(_plant("plant-a"))
    other = _plant("plant-b")
    other.source_asset_id = "plant-a"

    with pytest.raises(RepositoryError, match="duplicate source mapping"):
        repo.add_plant(other)


def test_invalid_parents_are_rejected(application_session: Session) -> None:
    repo = AssetRepository(application_session)
    missing = uuid.uuid4()

    with pytest.raises(RepositoryError, match="parent plant does not exist"):
        repo.add_inverter(_inverter(missing))
    with pytest.raises(RepositoryError, match="parent inverter does not exist"):
        repo.add_string(_string(missing))
    with pytest.raises(RepositoryError, match="parent string does not exist"):
        repo.add_panel(_panel(missing))

    assert repo.get_plant(missing) is None
    plant = repo.add_plant(_plant())
    inverter = repo.add_inverter(_inverter(plant.id))
    assert repo.list_inverters(plant.id) == [inverter]
    assert repo.list_inverters(missing) == []


def test_set_active_rejects_a_missing_asset(application_session: Session) -> None:
    repo = AssetRepository(application_session)

    with pytest.raises(RepositoryError, match="plant does not exist"):
        repo.set_plant_active(uuid.uuid4(), False)


def test_asset_writes_stay_in_the_caller_transaction(
    application_session: Session,
) -> None:
    repo = AssetRepository(application_session)
    plant_id = repo.add_plant(_plant()).id

    application_session.rollback()

    assert repo.get_plant(plant_id) is None


def test_user_lookup_stores_hash_without_verification(
    application_session: Session,
) -> None:
    repo = UserRepository(application_session)
    user = repo.add(_user())

    assert repo.get(user.id) is user
    assert repo.get_by_username("master") is user
    assert repo.get_by_email("master@example.com") is user
    assert user.password_hash == "stored-hash"

    assert repo.update_password_hash(user.id, "replacement-hash").password_hash == (
        "replacement-hash"
    )
    assert repo.set_active(user.id, False).active is False


def test_duplicate_username_and_email_are_rejected(
    application_session: Session,
) -> None:
    repo = UserRepository(application_session)
    repo.add(_user())

    with pytest.raises(RepositoryError, match="duplicate username"):
        repo.add(_user(email="other@example.com"))
    with pytest.raises(RepositoryError, match="duplicate email"):
        repo.add(_user(username="other"))
    with pytest.raises(RepositoryError, match="user does not exist"):
        repo.update_password_hash(uuid.uuid4(), "replacement-hash")

    assert repo.get_by_username("master").password_hash == "stored-hash"


def test_configuration_upsert_replaces_the_same_category_and_key(
    application_session: Session,
) -> None:
    repo = ConfigurationRepository(application_session)
    created = repo.upsert("detection", "enabled", {"on": True})
    replaced = repo.upsert("detection", "enabled", {"on": False})
    other = repo.upsert("logging", "enabled", {"on": True})

    assert replaced.id == created.id
    loaded = repo.get("detection", "enabled")
    assert loaded is not None
    assert loaded.value_json == {"on": False}
    assert other.id != created.id
    assert repo.get("detection", "missing") is None


@pytest.mark.parametrize(
    "key",
    ["secret", "db_password", "api_token", "JWT_SECRET", "tokenizer"],
)
def test_configuration_rejects_secret_keys(
    application_session: Session, key: str
) -> None:
    repo = ConfigurationRepository(application_session)

    with pytest.raises(RepositoryError, match="not allowed"):
        repo.upsert("runtime", key, {"value": 1})
    with pytest.raises(RepositoryError, match="not allowed"):
        repo.get("runtime", key)

    stored = application_session.scalar(
        select(func.count()).select_from(SystemConfiguration)
    )
    assert stored == 0


def test_audit_append_and_query(application_session: Session) -> None:
    user = UserRepository(application_session).add(_user())
    repo = AuditRepository(application_session)
    first_at = datetime(2026, 1, 1, tzinfo=UTC)
    second_at = datetime(2026, 1, 1, 0, 10, tzinfo=UTC)
    first = repo.append(_audit("create", "plant-1", first_at, user.id))
    second = repo.append(_audit("rename", "plant-1", second_at))
    repo.append(_audit("create", "plant-2", second_at))

    loaded = repo.get(first.id)
    assert loaded is not None
    assert loaded.action == "create"
    assert loaded.user_id == user.id
    assert loaded.context_json == {"code": "plant-1"}
    assert [record.id for record in repo.list_by_resource("plant", "plant-1")] == [
        first.id,
        second.id,
    ]


def test_audit_append_rejects_an_unknown_user(application_session: Session) -> None:
    repo = AuditRepository(application_session)

    with pytest.raises(RepositoryError, match="conflicts with an existing row"):
        repo.append(
            _audit("create", "plant-1", datetime(2026, 1, 1, tzinfo=UTC), uuid.uuid4())
        )

    kept = repo.append(_audit("create", "plant-1", datetime(2026, 1, 1, tzinfo=UTC)))
    assert repo.get(kept.id) is not None


def test_audit_repository_has_no_update_or_delete() -> None:
    public_methods = {
        name
        for name in dir(AuditRepository)
        if not name.startswith("_") and callable(getattr(AuditRepository, name))
    }

    assert "update" not in public_methods
    assert "delete" not in public_methods
    assert {"append", "get", "list_by_resource"} <= public_methods


def test_audit_update_is_rejected(application_session: Session) -> None:
    repo = AuditRepository(application_session)
    record = repo.append(
        _audit("create", "plant-1", datetime(2026, 1, 1, tzinfo=UTC))
    )
    record.action = "tamper"

    with pytest.raises(RepositoryError, match="append-only"):
        application_session.flush()


def test_audit_delete_is_rejected(application_session: Session) -> None:
    repo = AuditRepository(application_session)
    record = repo.append(
        _audit("create", "plant-1", datetime(2026, 1, 1, tzinfo=UTC))
    )
    application_session.delete(record)

    with pytest.raises(RepositoryError, match="append-only"):
        application_session.flush()
