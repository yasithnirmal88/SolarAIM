import uuid

import pytest

from app.cli.__main__ import main
from app.cli.catalog import (
    INVERTER_CODES,
    LOGGER_CODE,
    MASTER_USERNAME,
    NAMESPACE,
    PANELS_PER_STRING,
    PLANT_CODE,
    STRINGS_PER_INVERTER,
    mppt_group,
    panel_code,
    stable_id,
    string_code,
    user_id,
)


def test_seed_command_requires_a_password(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("SEED_MASTER_PASSWORD", raising=False)

    assert main(["seed"]) == 1
    captured = capsys.readouterr()
    assert captured.err.strip() == "SEED_MASTER_PASSWORD is required"
    assert captured.out == ""


def test_stable_id_is_uuid5_of_the_code() -> None:
    code = "mdb1-inverter-01-pv07"

    assert stable_id(code) == uuid.uuid5(NAMESPACE, code)
    assert stable_id(code) == stable_id(code)
    assert stable_id(code) != stable_id("mdb1-inverter-01-pv08")


def test_demo_catalog_ids_are_unique() -> None:
    codes = [PLANT_CODE, *INVERTER_CODES, f"user:{MASTER_USERNAME}"]
    for inverter_code in INVERTER_CODES:
        for index in range(1, STRINGS_PER_INVERTER + 1):
            code = string_code(inverter_code, index)
            codes.append(code)
            for position in range(1, PANELS_PER_STRING + 1):
                codes.append(panel_code(code, position))

    ids = [stable_id(code) for code in codes]

    assert len(ids) == len(set(ids))
    assert len(codes) == 1 + 2 + 1 + (2 * 28) + (2 * 28 * 2)
    assert LOGGER_CODE == "mdb1"
    assert INVERTER_CODES == ("mdb1-inverter-01", "mdb1-inverter-02")
    assert user_id(MASTER_USERNAME) == stable_id(f"user:{MASTER_USERNAME}")


def test_each_inverter_has_pv01_through_pv28_and_mppt_groups() -> None:
    suffixes = [
        string_code("mdb1-inverter-01", index).rsplit("-", 1)[-1]
        for index in range(1, STRINGS_PER_INVERTER + 1)
    ]

    assert STRINGS_PER_INVERTER == 28
    assert PANELS_PER_STRING == 2
    assert suffixes == [f"pv{index:02d}" for index in range(1, 29)]
    assert [mppt_group(index) for index in (1, 4, 5, 28)] == [1, 1, 2, 7]
    assert string_code("mdb1-inverter-01", 7) == "mdb1-inverter-01-pv07"
    assert string_code("mdb1-inverter-02", 28) == "mdb1-inverter-02-pv28"
    assert panel_code("mdb1-inverter-01-pv01", 2) == "mdb1-inverter-01-pv01-panel-02"
