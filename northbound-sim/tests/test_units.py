from datetime import UTC, datetime, timedelta
from pathlib import Path

from openpyxl import load_workbook

from northbound_sim.clock import SimClock
from northbound_sim.loader.xlsx import load_report
from northbound_sim.model import parse_file_name
from northbound_sim.states import state_code
from northbound_sim.trim import trim_file

REPO = Path(__file__).resolve().parents[2]


def test_loader_is_a_verbatim_copy_of_the_mock_loader():
    mock = REPO / "mock-fusionsolar" / "mock_fusionsolar" / "loader"
    ours = REPO / "northbound-sim" / "northbound_sim" / "loader"
    for name in ("headers.py", "xlsx.py"):
        original = (mock / name).read_text().replace("mock_fusionsolar.", "northbound_sim.")
        assert (ours / name).read_text() == original, f"{name} drifted from mock-fusionsolar"


def test_export_status_texts_map_to_documented_codes():
    assert state_code("Grid connected") == 512
    assert state_code("Standby :  no sunlight") == 40960
    assert state_code("Standby : initialization") == 0
    assert state_code("Standby : insulation resistance detection") == 1
    assert state_code("Standby : sunlight detection") == 2
    assert state_code("Shutdown: DC switch disconnected") == 774
    assert state_code("something new") is None
    assert state_code(None) is None


def test_file_name_identity():
    ident = parse_file_name(Path("Inverter_BN2531044120_MDB1 - Inverter-01_22858218_20260928000000_20260928235959.xlsx"))
    assert ident is not None
    assert (ident.serial, ident.name, ident.device_id) == ("BN2531044120", "MDB1 - Inverter-01", 22858218)
    assert parse_file_name(Path("odd.xlsx")) is None


def test_clock_speed_and_jump():
    wall = [datetime(2026, 1, 1, tzinfo=UTC)]
    clock = SimClock(datetime(2025, 12, 1, 12, tzinfo=UTC), 60, lambda: wall[0])
    wall[0] += timedelta(seconds=10)
    assert clock.now() == datetime(2025, 12, 1, 12, 10, tzinfo=UTC)
    clock.set(speed=0)
    wall[0] += timedelta(seconds=10)
    assert clock.now() == datetime(2025, 12, 1, 12, 10, tzinfo=UTC)
    clock.set(at=datetime(2025, 12, 2, tzinfo=UTC))
    assert clock.now() == datetime(2025, 12, 2, tzinfo=UTC)


def test_trim_keeps_rows_in_range_and_rewrites_the_range(sample_reports, tmp_path):
    src = next((sample_reports / "Inverter").glob("*.xlsx"))
    original = load_report(src, "Asia/Colombo")
    from datetime import date

    target, count = trim_file(src, tmp_path, date(2026, 9, 28), date(2026, 9, 29))
    assert target is not None and count == len(original.rows)
    assert target.name.endswith("_20260928000000_20260928235959.xlsx")
    trimmed = load_report(target, "Asia/Colombo")
    assert trimmed.covered_dates == original.covered_dates
    assert [r.observed_at for r in trimmed.rows] == [r.observed_at for r in original.rows]
    assert trimmed.rows[50].values == original.rows[50].values
    none, zero = trim_file(src, tmp_path / "x", date(2026, 10, 1), date(2026, 10, 2))
    assert none is None and zero == 0


def test_trim_rewrites_row_one(sample_reports, tmp_path):
    from datetime import date

    src = next((sample_reports / "EMI").glob("*.xlsx"))
    target, _ = trim_file(src, tmp_path, date(2026, 9, 28), date(2026, 9, 29))
    sheet = load_workbook(target, read_only=True)["5 minutes"]
    first = " ".join(str(v) for v in next(sheet.iter_rows(values_only=True)) if v is not None)
    assert "2026-09-28 00:00:00 - 2026-09-28 23:59:59" in first


def test_trim_clips_the_original_range(sample_reports, tmp_path):
    from datetime import date

    src = next((sample_reports / "SmartLogger").glob("*.xlsx"))
    target, count = trim_file(src, tmp_path, date(2026, 9, 1), date(2026, 10, 1))
    assert count > 0
    # Original range is one day inside September: the name keeps that day.
    assert target.name.endswith("_20260928000000_20260928235959.xlsx")
