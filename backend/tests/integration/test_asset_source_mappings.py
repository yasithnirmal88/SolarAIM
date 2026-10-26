"""Second source identity on an existing asset, without touching its columns."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cli.__main__ import main
from app.core.config import get_settings
from app.core.errors import ValidationError
from app.models.application.assets import (
    AssetSourceMapping,
    Inverter,
    Plant,
    SolarString,
)
from app.models.telemetry.readings import StringReading
from app.services.assets.mapping import (
    AssetMappingService,
    MappingProposal,
)
from app.services.ingestion.service import IngestionService
from app.services.operations.service import OperationsService
from app.sources.dto import (
    SourceAsset,
    SourceBatch,
    SourceHealth,
    StringReadingDTO,
)
from tests.conftest import AssetFactory

_WINDOW = datetime(2026, 9, 28, 7, 30, tzinfo=UTC)
_STRING_CODE = "mdb1-inverter-01-pv07"


class _Catalog:
    """Source catalog for a dry-run. Readings are unused."""

    def __init__(self, assets: list[SourceAsset]) -> None:
        self.source_key = "northbound"
        self._assets = assets

    def fetch_assets(self) -> list[SourceAsset]:
        return [asset.model_copy(deep=True) for asset in self._assets]

    def fetch_readings(
        self, window_start: datetime, window_end: datetime
    ) -> SourceBatch:
        return _empty_batch(self.source_key, window_start, window_end)

    def fetch_history(
        self, start: datetime, end: datetime
    ) -> Iterator[SourceBatch]:
        return iter(())

    def health(self) -> SourceHealth:
        return SourceHealth(ok=True, source_time=None)


class _Readings:
    """One string reading, and no assets for a follow-up sync to create."""

    def __init__(self, source_key: str, source_asset_id: str) -> None:
        self.source_key = source_key
        self._source_asset_id = source_asset_id

    def fetch_assets(self) -> list[SourceAsset]:
        return []

    def fetch_readings(
        self, window_start: datetime, window_end: datetime
    ) -> SourceBatch:
        batch = _empty_batch(self.source_key, window_start, window_end)
        return batch.model_copy(
            update={
                "strings": [
                    StringReadingDTO(
                        source_asset_id=self._source_asset_id,
                        observed_at=window_start,
                        current_a=8.0,
                        voltage_v=400.0,
                    )
                ]
            }
        )

    def fetch_history(
        self, start: datetime, end: datetime
    ) -> Iterator[SourceBatch]:
        return iter(())

    def health(self) -> SourceHealth:
        return SourceHealth(ok=True, source_time=_WINDOW)


class _AdoptingReadings(_Readings):
    """Unknown northbound reading whose asset list would adopt a code match."""

    def __init__(self, plant_code: str) -> None:
        super().__init__("northbound", "NB-UNKNOWN")
        self.asset_fetches = 0
        self._plant_code = plant_code

    def fetch_assets(self) -> list[SourceAsset]:
        self.asset_fetches += 1
        return [
            SourceAsset(
                kind="plant",
                source_key="northbound",
                source_asset_id="NB-PLANT",
                parent_source_asset_id=None,
                code=self._plant_code,
                name="Renamed by sync",
                extra={"timezone": "Asia/Colombo"},
            )
        ]


def test_dry_run_prints_a_code_match_and_writes_nothing(
    application_session: Session,
    asset_factory: AssetFactory,
    capsys: pytest.CaptureFixture[str],
) -> None:
    plant = asset_factory.plant(
        code="vallibel-dolahena-plant-1",
        name="Vallibel Dolahena - Plant 1",
        source_key="mock",
        source_asset_id="mock-plant",
    )
    application_session.commit()

    code = main(["sync-assets", "--source", "fake", "--dry-run"])
    captured = capsys.readouterr()

    assert code == 0, captured.err
    assert (
        "proposed "
        "asset_type=plant "
        f"asset_id={plant.id} "
        "source_key=fake "
        "source_asset_id=vallibel-dolahena-plant-1 "
        "code=vallibel-dolahena-plant-1"
    ) in captured.out
    assert captured.out.count("proposed ") == 1
    assert captured.out.count("unmatched ") == 4
    application_session.expire_all()
    assert _count(application_session, AssetSourceMapping) == 0
    assert _count(application_session, Plant) == 1
    assert _count(application_session, Inverter) == 0
    assert _count(application_session, SolarString) == 0
    reloaded = application_session.get(Plant, plant.id)
    assert reloaded is not None
    assert reloaded.source_key == "mock"
    assert reloaded.source_asset_id == "mock-plant"
    assert reloaded.code == "vallibel-dolahena-plant-1"
    assert reloaded.name == "Vallibel Dolahena - Plant 1"


def test_northbound_sync_without_dry_run_writes_nothing(
    application_session: Session,
    asset_factory: AssetFactory,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plant = asset_factory.plant(
        code="vallibel-dolahena-plant-1",
        source_key="mock",
        source_asset_id="mock-plant",
    )
    application_session.commit()

    flagged = main(["sync-assets", "--source", "northbound"])
    flagged_err = capsys.readouterr().err
    monkeypatch.setenv("SOURCE_ADAPTER", "northbound")
    configured = main(["sync-assets"])
    configured_err = capsys.readouterr().err

    assert flagged == 2
    assert "requires --dry-run" in flagged_err
    assert configured == 2
    assert "requires --dry-run" in configured_err
    application_session.expire_all()
    reloaded = application_session.get(Plant, plant.id)
    assert reloaded is not None
    assert reloaded.source_key == "mock"
    assert reloaded.source_asset_id == "mock-plant"
    assert _count(application_session, AssetSourceMapping) == 0


def test_operations_sync_refuses_northbound(
    application_session: Session, telemetry_session: Session
) -> None:
    settings = get_settings().model_copy(
        update={
            "source_adapter": "northbound",
            "northbound_base_url": "https://nbi.example.test",
            "northbound_user_name": "nb-user-example",
            "northbound_system_code": "nb-system-code-example",
        }
    )

    with pytest.raises(ValidationError, match="asset mappings"):
        OperationsService(
            application_session, telemetry_session, settings
        ).sync_assets()


def test_unknown_northbound_reading_does_not_sync_assets(
    application_session: Session,
    asset_factory: AssetFactory,
    telemetry_session: Session,
) -> None:
    plant = asset_factory.plant(
        code="vallibel-dolahena-plant-1",
        source_key="mock",
        source_asset_id="mock-plant",
    )
    source = _AdoptingReadings(plant.code)

    result = IngestionService(
        application_session,
        telemetry_session,
        source,
        get_settings(),
    ).run_cycle(_WINDOW)

    assert source.asset_fetches == 0
    assert result.status == "partial"
    assert result.readings_stored == 0
    assert result.readings_rejected == 1
    assert result.error_summary == "unknown_asset=1"
    application_session.expire_all()
    reloaded = application_session.get(Plant, plant.id)
    assert reloaded is not None
    assert reloaded.source_key == "mock"
    assert reloaded.source_asset_id == "mock-plant"
    assert reloaded.name == "Vallibel Dolahena - Plant 1"


def test_code_match_proposes_the_existing_string(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    inverter, solar_string = _mock_string(asset_factory)
    _confirm_inverter(application_session, inverter)

    result = AssetMappingService(application_session).dry_run(
        _Catalog([_string_asset(_STRING_CODE, "PV07")])
    )

    assert result.proposed == (
        MappingProposal(
            asset_type="string",
            asset_id=solar_string.id,
            source_key="northbound",
            source_asset_id="NB-PV",
            code=_STRING_CODE,
        ),
    )
    assert result.unmatched == ()
    _assert_mock_string_unchanged(application_session, solar_string)
    assert _count(application_session, SolarString) == 1
    assert _count(application_session, AssetSourceMapping) == 1


def test_single_name_match_proposes_that_string(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    inverter, solar_string = _mock_string(asset_factory)
    _confirm_inverter(application_session, inverter)

    result = AssetMappingService(application_session).dry_run(
        _Catalog([_string_asset("other-code", "PV07")])
    )

    assert [row.asset_id for row in result.proposed] == [solar_string.id]
    assert result.unmatched == ()


def test_ambiguous_name_does_not_propose(
    application_session: Session, asset_factory: AssetFactory
) -> None:
    inverter, first = _mock_string(asset_factory)
    second = asset_factory.string(
        inverter,
        source_key="mock",
        source_asset_id="mock-pv-b",
        code="mdb1-inverter-01-pv08",
        name="PV07",
        monitored=True,
    )
    _confirm_inverter(application_session, inverter)

    result = AssetMappingService(application_session).dry_run(
        _Catalog([_string_asset("other-code", "PV07", "NB-AMBIGUOUS")])
    )

    assert result.proposed == ()
    assert [row.source_asset_id for row in result.unmatched] == ["NB-AMBIGUOUS"]
    assert first.id not in {row.asset_id for row in result.proposed}
    assert second.id not in {row.asset_id for row in result.proposed}
    assert _count(application_session, SolarString) == 2


def test_confirmed_mapping_keeps_the_mock_column_and_stores_the_reading(
    application_session: Session,
    asset_factory: AssetFactory,
    telemetry_session: Session,
) -> None:
    _inverter, solar_string = _mock_string(asset_factory)
    mapping = AssetMappingService(application_session).confirm(
        "string",
        solar_string.id,
        "northbound",
        "NB-PV",
    )
    assert mapping.confirmed_at.tzinfo is not None
    _assert_mock_string_unchanged(application_session, solar_string)

    result = IngestionService(
        application_session,
        telemetry_session,
        _Readings("northbound", "NB-PV"),
        get_settings(),
    ).run_cycle(_WINDOW)

    assert result.status == "succeeded"
    assert result.readings_stored == 1
    stored = list(telemetry_session.scalars(select(StringReading)).all())
    assert len(stored) == 1
    assert stored[0].string_id == solar_string.id
    assert stored[0].source_key == "northbound"
    application_session.expire_all()
    _assert_mock_string_unchanged(application_session, solar_string)
    assert _count(application_session, Plant) == 1
    assert _count(application_session, SolarString) == 1


@pytest.mark.parametrize("source_key", ["mock", "fake"])
def test_cycles_resolve_through_source_columns_without_a_mapping_row(
    application_session: Session,
    asset_factory: AssetFactory,
    telemetry_session: Session,
    source_key: str,
) -> None:
    source_asset_id = f"{source_key}-pv"
    solar_string = asset_factory.string(
        source_key=source_key,
        source_asset_id=source_asset_id,
        code=f"{source_key}-pv01",
        name="PV01",
    )

    result = IngestionService(
        application_session,
        telemetry_session,
        _Readings(source_key, source_asset_id),
        get_settings(),
    ).run_cycle(_WINDOW)

    assert result.status == "succeeded"
    assert result.readings_stored == 1
    stored = list(telemetry_session.scalars(select(StringReading)).all())
    assert len(stored) == 1
    assert stored[0].string_id == solar_string.id
    assert stored[0].source_key == source_key
    assert _count(application_session, AssetSourceMapping) == 0


def _mock_string(factory: AssetFactory) -> tuple[Inverter, SolarString]:
    inverter = factory.inverter(
        source_key="mock",
        source_asset_id="mock-inv",
        code="mdb1-inverter-01",
        name="MDB1 - Inverter-01",
    )
    solar_string = factory.string(
        inverter,
        source_key="mock",
        source_asset_id="mock-pv",
        code=_STRING_CODE,
        name="PV07",
        monitored=True,
    )
    return inverter, solar_string


def _confirm_inverter(session: Session, inverter: Inverter) -> None:
    AssetMappingService(session).confirm(
        "inverter", inverter.id, "northbound", "NB-INV"
    )


def _string_asset(code: str, name: str, source_asset_id: str = "NB-PV") -> SourceAsset:
    return SourceAsset(
        kind="string",
        source_key="northbound",
        source_asset_id=source_asset_id,
        parent_source_asset_id="NB-INV",
        code=code,
        name=name,
    )


def _empty_batch(
    source_key: str, window_start: datetime, window_end: datetime
) -> SourceBatch:
    return SourceBatch(
        source_key=source_key,
        window_start=window_start,
        window_end=window_end,
        source_time=window_end,
        strings=[],
        inverters=[],
        environment=[],
        plant=[],
    )


def _assert_mock_string_unchanged(
    session: Session, solar_string: SolarString
) -> None:
    session.expire_all()
    reloaded = session.get(SolarString, solar_string.id)
    assert reloaded is not None
    assert reloaded.id == solar_string.id
    assert reloaded.source_key == "mock"
    assert reloaded.source_asset_id == "mock-pv"
    assert reloaded.code == _STRING_CODE
    assert reloaded.name == "PV07"
    assert reloaded.monitored is True


def _count(session: Session, model: type[object]) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)
