from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from mock_fusionsolar.replay.clock import SimulatedClock

_ZONE = ZoneInfo("Asia/Colombo")
_ORIGIN = datetime(2026, 9, 28, tzinfo=_ZONE)
_OFFSET = timedelta(hours=5, minutes=30)


class _Wall:
    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment

    def advance(self, delta: timedelta) -> None:
        self.moment += delta


def _clock(
    *,
    replay_start: datetime | None = _ORIGIN,
    covered_dates: tuple[date, ...] = (),
    speed: int = 1,
) -> tuple[SimulatedClock, _Wall]:
    wall = _Wall(datetime(2026, 1, 1, tzinfo=timezone.utc))
    clock = SimulatedClock(
        plant_timezone="Asia/Colombo",
        covered_dates=covered_dates,
        replay_start=replay_start,
        speed=speed,
        wall_clock=wall,
    )
    return clock, wall


def test_speed_change_preserves_continuity() -> None:
    clock, wall = _clock()
    assert clock.now() == _ORIGIN
    assert clock.now().utcoffset() == _OFFSET

    wall.advance(timedelta(minutes=10))
    before = clock.now()
    assert before == _ORIGIN + timedelta(minutes=10)

    clock.set_speed(12)
    assert clock.speed == 12
    assert clock.paused is False
    assert clock.now() == before
    assert clock.replay_start == before

    wall.advance(timedelta(minutes=5))
    after_twelve = clock.now()
    assert after_twelve == before + timedelta(hours=1)

    clock.set_speed(60)
    assert clock.now() == after_twelve
    assert clock.replay_start == after_twelve

    wall.advance(timedelta(minutes=1))
    assert clock.now() == after_twelve + timedelta(hours=1)


def test_jump_to_sets_now_exactly_and_keeps_speed() -> None:
    clock, wall = _clock(speed=12)
    wall.advance(timedelta(minutes=5))
    assert clock.now() != _ORIGIN

    target = datetime(2026, 9, 28, 15, 30, tzinfo=_ZONE)
    clock.jump_to(target.astimezone(timezone.utc))

    assert clock.now() == target
    assert clock.replay_start == target
    assert clock.speed == 12
    assert clock.now().utcoffset() == _OFFSET

    wall.advance(timedelta(minutes=1))
    assert clock.now() == target + timedelta(minutes=12)

    naive = datetime(2026, 9, 28, 18, 0)
    clock.jump_to(naive)
    assert clock.now() == datetime(2026, 9, 28, 18, 0, tzinfo=_ZONE)
    assert clock.speed == 12


def test_speed_zero_pauses_until_the_speed_changes() -> None:
    clock, wall = _clock()
    wall.advance(timedelta(minutes=10))
    frozen = clock.now()

    clock.set_speed(0)
    assert clock.paused is True
    assert clock.speed == 0
    assert clock.now() == frozen

    wall.advance(timedelta(hours=3))
    assert clock.now() == frozen

    clock.jump_to(datetime(2026, 9, 29, 1, 0, tzinfo=_ZONE))
    jumped = datetime(2026, 9, 29, 1, 0, tzinfo=_ZONE)
    assert clock.now() == jumped
    assert clock.paused is True

    wall.advance(timedelta(hours=2))
    assert clock.now() == jumped

    clock.set_speed(1)
    assert clock.paused is False
    assert clock.now() == jumped

    wall.advance(timedelta(minutes=2))
    assert clock.now() == jumped + timedelta(minutes=2)


def test_default_replay_start_is_the_first_covered_local_midnight() -> None:
    clock, _wall = _clock(
        replay_start=None,
        covered_dates=(date(2026, 9, 29), date(2026, 9, 28)),
    )

    assert clock.now() == _ORIGIN
    assert clock.replay_start == _ORIGIN
    assert clock.speed == 1


def test_configured_replay_start_overrides_the_covered_day() -> None:
    clock, _wall = _clock(
        replay_start=datetime(2026, 10, 1, 6, 0),
        covered_dates=(date(2026, 9, 28),),
    )

    assert clock.now() == datetime(2026, 10, 1, 6, 0, tzinfo=_ZONE)


def test_speed_must_be_one_of_the_allowed_values() -> None:
    with pytest.raises(ValueError):
        _clock(speed=2)

    clock, _wall = _clock()
    with pytest.raises(ValueError):
        clock.set_speed(7)

    assert clock.speed == 1
    assert clock.now() == _ORIGIN


def test_clock_requires_a_start_or_a_covered_day() -> None:
    with pytest.raises(ValueError):
        _clock(replay_start=None)
