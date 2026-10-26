from datetime import UTC, datetime

import pytest

from app.cli import ingest
from app.cli.__main__ import main
from app.cli.ingest import resolve_backfill_range
from app.sources.fake import FakeSourceClient

# Local 26 Sep midnight, up to the fake source time (08:00Z on local 28 Sep).
_RANGE = (
    datetime(2026, 9, 25, 18, 30, tzinfo=UTC),
    datetime(2026, 9, 28, 8, 0, tzinfo=UTC),
)


def test_days_and_local_dates_cover_the_same_range() -> None:
    source = FakeSourceClient()

    by_days = resolve_backfill_range(
        source, days=3, start=None, end=None, interval_minutes=10
    )
    by_dates = resolve_backfill_range(
        source,
        days=None,
        start="2026-09-26",
        end="2026-09-29",
        interval_minutes=10,
    )

    assert by_days == _RANGE
    assert by_dates == _RANGE


def test_end_is_floored_to_the_latest_completed_source_window() -> None:
    class _Clock(FakeSourceClient):
        def health(self):
            health = super().health()
            return health.model_copy(
                update={"source_time": datetime(2026, 9, 28, 8, 7, tzinfo=UTC)}
            )

    _, end = resolve_backfill_range(
        _Clock(), days=1, start=None, end=None, interval_minutes=10
    )

    assert end == datetime(2026, 9, 28, 8, 0, tzinfo=UTC)


def test_date_only_backfill_uses_the_stored_plant_timezone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ingest, "_stored_plant_timezone", lambda: "Asia/Colombo")

    by_days = resolve_backfill_range(
        _PlantWithoutTimezone(),
        days=3,
        start=None,
        end=None,
        interval_minutes=10,
    )
    by_dates = resolve_backfill_range(
        _PlantWithoutTimezone(),
        days=None,
        start="2026-09-26",
        end="2026-09-29",
        interval_minutes=10,
    )

    assert by_days == _RANGE
    assert by_dates == _RANGE


def test_date_only_backfill_without_a_timezone_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ingest, "_stored_plant_timezone", lambda: None)

    with pytest.raises(ValueError, match="plant timezone is missing"):
        resolve_backfill_range(
            _PlantWithoutTimezone(),
            days=1,
            start=None,
            end=None,
            interval_minutes=10,
        )


def test_offset_timestamps_stay_absolute_instants() -> None:
    start, end = resolve_backfill_range(
        FakeSourceClient(),
        days=None,
        start="2026-09-26T00:00:00+00:00",
        end="2026-09-28T00:00:00Z",
        interval_minutes=10,
    )

    assert (start, end) == (
        datetime(2026, 9, 26, tzinfo=UTC),
        datetime(2026, 9, 28, tzinfo=UTC),
    )


def test_range_entirely_after_source_time_is_rejected() -> None:
    with pytest.raises(ValueError, match="nothing to backfill"):
        resolve_backfill_range(
            FakeSourceClient(),
            days=None,
            start="2026-09-28T09:00:00Z",
            end="2026-09-28T10:00:00Z",
            interval_minutes=10,
        )


class _PlantWithoutTimezone(FakeSourceClient):
    def fetch_assets(self):
        assets = super().fetch_assets()
        for asset in assets:
            if asset.kind == "plant":
                asset.extra.pop("timezone", None)
        return assets


def test_commands_reject_bad_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["backfill"]) == 2
    assert main(["backfill", "--days", "0"]) == 2
    assert main(["backfill", "--days", "3", "--from", "2026-09-26"]) == 2
    assert main(["run-cycle"]) == 2
    assert main(["run-cycle", "--window-start", "2026-09-28T07:30:00"]) == 2
    assert "offset" in capsys.readouterr().err
