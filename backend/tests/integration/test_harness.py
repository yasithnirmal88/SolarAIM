from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.application import get_application_session_factory
from app.models.application.assets import Inverter, Panel, Plant, SolarString


def test_database_tests_are_marked_integration(
    request: pytest.FixtureRequest,
) -> None:
    assert request.node.get_closest_marker("integration") is not None


def test_asset_factory_persists_a_hierarchy(
    asset_factory: Any, application_session: Session
) -> None:
    panel = asset_factory.panel()
    assert isinstance(panel, Panel)
    solar_string = application_session.get(SolarString, panel.string_id)
    assert solar_string is not None
    inverter = application_session.get(Inverter, solar_string.inverter_id)
    assert inverter is not None
    assert inverter.logger_code == "mdb1"
    plant = application_session.get(Plant, inverter.plant_id)
    assert plant is not None
    assert plant.timezone == "Asia/Colombo"

    other = asset_factory.plant()
    assert other.id != plant.id
    assert other.code != plant.code


def test_committed_plant_is_visible_in_its_own_test() -> None:
    with get_application_session_factory()() as session:
        session.add(
            Plant(
                code="harness-leftover",
                name="Leftover",
                timezone="Asia/Colombo",
            )
        )
        session.commit()
        found = session.scalar(
            select(Plant).where(Plant.code == "harness-leftover")
        )
    assert found is not None


def test_committed_rows_are_truncated_before_the_next_test() -> None:
    with get_application_session_factory()() as session:
        remaining = session.scalar(select(func.count()).select_from(Plant))
    assert remaining == 0
