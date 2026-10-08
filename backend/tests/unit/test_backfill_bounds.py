from datetime import UTC, datetime

import pytest

from app.cli.__main__ import main
from app.cli.ingest import resolve_backfill_range
from app.sources.fake import FakeSourceClient

_RANGE = (
    datetime(2026, 9, 25, 18, 30, tzinfo=UTC),
    datetime(2026, 9, 28, 18, 30, tzinfo=UTC),
)


def test_days_and_local_dates_cover_the_same_range() -> None:
    source = FakeSourceClient()

    by_days = resolve_backfill_range(source, days=3, start=None, end=None)
    by_dates = resolve_backfill_range(
        source, days=None, start="2026-09-26", end="2026-09-29"
    )

    assert by_days == _RANGE
    assert by_dates == _RANGE


def test_offset_timestamps_stay_absolute_instants() -> None:
    start, end = resolve_backfill_range(
        FakeSourceClient(),
        days=None,
        start="2026-09-26T00:00:00+00:00",
        end="2026-09-28T00:00:00Z",
    )

    assert (start, end) == (
        datetime(2026, 9, 26, tzinfo=UTC),
        datetime(2026, 9, 28, tzinfo=UTC),
    )


def test_commands_reject_bad_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["backfill"]) == 2
    assert main(["backfill", "--days", "0"]) == 2
    assert main(["backfill", "--days", "3", "--from", "2026-09-26"]) == 2
    assert main(["run-cycle"]) == 2
    assert main(["run-cycle", "--window-start", "2026-09-28T07:30:00"]) == 2
    assert "offset" in capsys.readouterr().err
