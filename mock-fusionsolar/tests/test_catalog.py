from pathlib import Path

import pytest

from mock_fusionsolar.loader.xlsx import LoadedReport, load_reports
from mock_fusionsolar.model.catalog import (
    Catalog,
    Device,
    DeviceType,
    build_catalog,
    serial_from_file_name,
    slug,
)

_REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports"
_TZ = "Asia/Colombo"
_PLANT_ID = "vallibel-dolahena-plant-1"
_INVERTER_ID = "BN2531044120"


@pytest.fixture(scope="module")
def reports() -> list[LoadedReport]:
    return load_reports(_REPORTS_DIR, _TZ)


@pytest.fixture(scope="module")
def catalog(reports: list[LoadedReport]) -> Catalog:
    return build_catalog(reports, _TZ, unmonitored_hint_max_current_a=1.0)


def _of_type(catalog: Catalog, device_type: DeviceType) -> list[Device]:
    return [d for d in catalog.devices if d.type is device_type]


def test_sample_inverter_yields_28_strings_with_4_hinted_unmonitored(
    catalog: Catalog,
) -> None:
    strings = _of_type(catalog, DeviceType.STRING)

    assert len(strings) == 28
    assert [s.name for s in strings if s.monitored_hint is False] == [
        "PV5",
        "PV14",
        "PV19",
        "PV24",
    ]
    assert all(s.parent_id == _INVERTER_ID for s in strings)


def test_codes_and_source_ids_follow_the_contract(catalog: Catalog) -> None:
    (plant,) = catalog.plants
    assert (plant.id, plant.code, plant.name, plant.timezone) == (
        _PLANT_ID,
        _PLANT_ID,
        "Vallibel Dolahena - Plant 1",
        _TZ,
    )

    loggers = _of_type(catalog, DeviceType.LOGGER)
    assert [(d.id, d.code, d.parent_id) for d in loggers] == [
        ("mdb1", "mdb1", _PLANT_ID),
        ("mdb2", "mdb2", _PLANT_ID),
    ]

    (inverter,) = _of_type(catalog, DeviceType.INVERTER)
    assert (inverter.id, inverter.code, inverter.parent_id) == (
        _INVERTER_ID,
        "mdb1-inverter-01",
        "mdb1",
    )

    pv7 = next(d for d in catalog.devices if d.name == "PV7")
    assert (pv7.id, pv7.code) == (f"{_INVERTER_ID}:PV7", "mdb1-inverter-01-pv07")

    (emi,) = _of_type(catalog, DeviceType.EMI)
    assert (emi.code, emi.parent_id) == ("emi-01", "mdb2")


def test_strict_zero_threshold_hints_only_pv14(reports: list[LoadedReport]) -> None:
    catalog = build_catalog(reports, _TZ, unmonitored_hint_max_current_a=0.01)

    strings = _of_type(catalog, DeviceType.STRING)
    assert [s.name for s in strings if s.monitored_hint is False] == ["PV14"]


def test_slug_and_serial_helpers() -> None:
    assert slug("MDB1 - Inverter-01") == "mdb1-inverter-01"
    assert serial_from_file_name(
        Path("Inverter_BN2531044120_MDB1 - Inverter-01_22858218_20260928_20260928.xlsx")
    ) == "BN2531044120"
    assert serial_from_file_name(Path("inverter.xlsx")) is None
