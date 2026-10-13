import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.services.analysis.confirmation import (
    CONFIRMATION_CYCLES,
    CycleOutcome,
    Effect,
    StateSnapshot,
    transition,
)
from app.services.analysis.fingerprints import LOW_CURRENT, ZERO_CURRENT

UTC = timezone.utc
INTERVAL = timedelta(minutes=10)
WINDOW = datetime(2026, 9, 1, 4, 30, tzinfo=UTC)
PREVIOUS = WINDOW - INTERVAL
GAP = WINDOW - (2 * INTERVAL)

CYCLE = uuid.UUID("00000000-0000-0000-0000-0000000000c1")
FIRST = uuid.UUID("00000000-0000-0000-0000-0000000000a1")
PRIOR = uuid.UUID("00000000-0000-0000-0000-0000000000b1")

FLAGGED = StateSnapshot(
    state="potential",
    consecutive_count=1,
    first_abnormal_cycle_id=CYCLE,
    last_abnormal_cycle_id=CYCLE,
    last_abnormal_window_start=WINDOW,
)
CONFIRMED = StateSnapshot(
    state="confirmed",
    consecutive_count=CONFIRMATION_CYCLES,
    first_abnormal_cycle_id=FIRST,
    last_abnormal_cycle_id=CYCLE,
    last_abnormal_window_start=WINDOW,
)
REFRESHED = StateSnapshot(
    state="confirmed",
    consecutive_count=3,
    first_abnormal_cycle_id=FIRST,
    last_abnormal_cycle_id=CYCLE,
    last_abnormal_window_start=WINDOW,
)
CLEARED = StateSnapshot(state="none", consecutive_count=0)


def _none() -> StateSnapshot:
    return StateSnapshot(state="none", consecutive_count=0)


def _potential(consecutive: bool) -> StateSnapshot:
    return StateSnapshot(
        state="potential",
        consecutive_count=1,
        first_abnormal_cycle_id=FIRST,
        last_abnormal_cycle_id=PRIOR,
        last_abnormal_window_start=PREVIOUS if consecutive else GAP,
    )


def _confirmed(consecutive: bool) -> StateSnapshot:
    return StateSnapshot(
        state="confirmed",
        consecutive_count=2,
        first_abnormal_cycle_id=FIRST,
        last_abnormal_cycle_id=PRIOR,
        last_abnormal_window_start=PREVIOUS if consecutive else GAP,
    )


def _apply(
    snapshot: StateSnapshot,
    outcome: CycleOutcome,
    fingerprint: str | None,
    *,
    row_fingerprint: str = LOW_CURRENT,
    cycle_id: uuid.UUID = CYCLE,
    window_start: datetime = WINDOW,
) -> tuple[StateSnapshot, tuple[Effect, ...]]:
    return transition(
        snapshot,
        outcome,
        fingerprint,
        row_fingerprint,
        cycle_id,
        window_start,
        INTERVAL,
    )


@pytest.mark.parametrize(
    ("snapshot", "outcome", "fingerprint", "expected", "effects"),
    [
        pytest.param(
            _none(), "abnormal", LOW_CURRENT, FLAGGED, ("flagged",),
            id="none_abnormal_same",
        ),
        pytest.param(
            _none(), "abnormal", ZERO_CURRENT, None, (),
            id="none_abnormal_other",
        ),
        pytest.param(_none(), "normal", None, None, (), id="none_normal"),
        pytest.param(
            _none(), "ineligible", None, None, (), id="none_ineligible"
        ),
        pytest.param(
            _potential(True),
            "abnormal",
            LOW_CURRENT,
            CONFIRMED,
            ("confirmed",),
            id="potential_consecutive_abnormal_same",
        ),
        pytest.param(
            _potential(True),
            "abnormal",
            ZERO_CURRENT,
            CLEARED,
            ("reset",),
            id="potential_consecutive_abnormal_other",
        ),
        pytest.param(
            _potential(True),
            "normal",
            None,
            CLEARED,
            ("reset",),
            id="potential_consecutive_normal",
        ),
        pytest.param(
            _potential(True),
            "ineligible",
            None,
            CLEARED,
            ("reset",),
            id="potential_consecutive_ineligible",
        ),
        pytest.param(
            _potential(False),
            "abnormal",
            LOW_CURRENT,
            FLAGGED,
            ("flagged",),
            id="potential_not_consecutive_abnormal_same",
        ),
        pytest.param(
            _potential(False),
            "abnormal",
            ZERO_CURRENT,
            CLEARED,
            ("reset",),
            id="potential_not_consecutive_abnormal_other",
        ),
        pytest.param(
            _potential(False),
            "normal",
            None,
            CLEARED,
            ("reset",),
            id="potential_not_consecutive_normal",
        ),
        pytest.param(
            _potential(False),
            "ineligible",
            None,
            CLEARED,
            ("reset",),
            id="potential_not_consecutive_ineligible",
        ),
        pytest.param(
            _confirmed(True),
            "abnormal",
            LOW_CURRENT,
            REFRESHED,
            ("refreshed",),
            id="confirmed_consecutive_abnormal_same",
        ),
        pytest.param(
            _confirmed(True),
            "abnormal",
            ZERO_CURRENT,
            None,
            (),
            id="confirmed_consecutive_abnormal_other",
        ),
        pytest.param(
            _confirmed(True),
            "normal",
            None,
            CLEARED,
            ("recovered",),
            id="confirmed_consecutive_normal",
        ),
        pytest.param(
            _confirmed(True),
            "ineligible",
            None,
            None,
            (),
            id="confirmed_consecutive_ineligible",
        ),
        pytest.param(
            _confirmed(False),
            "abnormal",
            LOW_CURRENT,
            FLAGGED,
            ("flagged",),
            id="confirmed_not_consecutive_abnormal_same",
        ),
        pytest.param(
            _confirmed(False),
            "abnormal",
            ZERO_CURRENT,
            None,
            (),
            id="confirmed_not_consecutive_abnormal_other",
        ),
        pytest.param(
            _confirmed(False),
            "normal",
            None,
            CLEARED,
            ("recovered",),
            id="confirmed_not_consecutive_normal",
        ),
        pytest.param(
            _confirmed(False),
            "ineligible",
            None,
            None,
            (),
            id="confirmed_not_consecutive_ineligible",
        ),
    ],
)
def test_transition_table(
    snapshot: StateSnapshot,
    outcome: CycleOutcome,
    fingerprint: str | None,
    expected: StateSnapshot | None,
    effects: tuple[Effect, ...],
) -> None:
    new, got = _apply(snapshot, outcome, fingerprint)
    assert got == effects
    assert new == (snapshot if expected is None else expected)
    if expected is None:
        assert new is snapshot


def test_cloud_abnormal_then_normal_does_not_confirm() -> None:
    first = uuid.uuid4()
    second = uuid.uuid4()
    flagged, first_effects = _apply(
        _none(),
        "abnormal",
        LOW_CURRENT,
        cycle_id=first,
        window_start=WINDOW,
    )
    cleared, second_effects = _apply(
        flagged,
        "normal",
        None,
        cycle_id=second,
        window_start=WINDOW + INTERVAL,
    )
    assert flagged.state == "potential"
    assert flagged.consecutive_count == 1
    assert first_effects == ("flagged",)
    assert cleared == CLEARED
    assert second_effects == ("reset",)
    assert "confirmed" not in first_effects + second_effects
    assert "recovered" not in second_effects


def test_sustained_fault_confirms_once_then_refreshes() -> None:
    assert CONFIRMATION_CYCLES == 2
    cycles = [uuid.uuid4() for _ in range(3)]
    windows = [WINDOW + (i * INTERVAL) for i in range(3)]

    potential, flagged = _apply(
        _none(),
        "abnormal",
        LOW_CURRENT,
        cycle_id=cycles[0],
        window_start=windows[0],
    )
    confirmed, confirmed_effects = _apply(
        potential,
        "abnormal",
        LOW_CURRENT,
        cycle_id=cycles[1],
        window_start=windows[1],
    )
    refreshed, refreshed_effects = _apply(
        confirmed,
        "abnormal",
        LOW_CURRENT,
        cycle_id=cycles[2],
        window_start=windows[2],
    )

    assert potential.consecutive_count == 1
    assert flagged == ("flagged",)
    assert confirmed.state == "confirmed"
    assert confirmed.consecutive_count == 2
    assert confirmed.first_abnormal_cycle_id == cycles[0]
    assert confirmed.last_abnormal_cycle_id == cycles[1]
    assert confirmed_effects == ("confirmed",)
    assert refreshed.state == "confirmed"
    assert refreshed.consecutive_count == 3
    assert refreshed.first_abnormal_cycle_id == cycles[0]
    assert refreshed.last_abnormal_cycle_id == cycles[2]
    assert refreshed.last_abnormal_window_start == windows[2]
    assert refreshed_effects == ("refreshed",)
    assert (flagged + confirmed_effects + refreshed_effects).count("confirmed") == 1


def test_skipped_window_restarts_at_one() -> None:
    first = uuid.uuid4()
    second = uuid.uuid4()
    potential, _ = _apply(
        _none(),
        "abnormal",
        LOW_CURRENT,
        cycle_id=first,
        window_start=WINDOW,
    )
    restarted, effects = _apply(
        potential,
        "abnormal",
        LOW_CURRENT,
        cycle_id=second,
        window_start=WINDOW + (2 * INTERVAL),
    )
    assert restarted.state == "potential"
    assert restarted.consecutive_count == 1
    assert restarted.first_abnormal_cycle_id == second
    assert restarted.last_abnormal_cycle_id == second
    assert effects == ("flagged",)
    assert "confirmed" not in effects


def test_fingerprint_change_resets_low_current_and_starts_zero_current() -> None:
    first = uuid.uuid4()
    second = uuid.uuid4()
    later = WINDOW + INTERVAL
    low, _ = _apply(
        _none(),
        "abnormal",
        LOW_CURRENT,
        cycle_id=first,
        window_start=WINDOW,
    )
    reset_low, low_effects = _apply(
        low,
        "abnormal",
        ZERO_CURRENT,
        cycle_id=second,
        window_start=later,
    )
    started, zero_effects = _apply(
        _none(),
        "abnormal",
        ZERO_CURRENT,
        row_fingerprint=ZERO_CURRENT,
        cycle_id=second,
        window_start=later,
    )
    assert low.state == "potential"
    assert reset_low == CLEARED
    assert low_effects == ("reset",)
    assert started.state == "potential"
    assert started.consecutive_count == 1
    assert started.first_abnormal_cycle_id == second
    assert zero_effects == ("flagged",)
    assert "confirmed" not in low_effects + zero_effects


def test_ineligible_after_confirmed_changes_nothing() -> None:
    confirmed = _confirmed(True)
    new, effects = _apply(confirmed, "ineligible", None)
    assert new is confirmed
    assert effects == ()


def test_normal_after_confirmed_recovers() -> None:
    new, effects = _apply(_confirmed(True), "normal", None)
    assert new == CLEARED
    assert effects == ("recovered",)


def test_confirmed_then_gap_then_abnormal_restarts_without_confirming() -> None:
    first = uuid.uuid4()
    second = uuid.uuid4()
    third = uuid.uuid4()
    potential, _ = _apply(
        _none(),
        "abnormal",
        LOW_CURRENT,
        cycle_id=first,
        window_start=WINDOW,
    )
    confirmed, confirmed_effects = _apply(
        potential,
        "abnormal",
        LOW_CURRENT,
        cycle_id=second,
        window_start=WINDOW + INTERVAL,
    )
    restarted, effects = _apply(
        confirmed,
        "abnormal",
        LOW_CURRENT,
        cycle_id=third,
        window_start=WINDOW + (3 * INTERVAL),
    )
    assert confirmed_effects == ("confirmed",)
    assert restarted.state == "potential"
    assert restarted.consecutive_count == 1
    assert restarted.first_abnormal_cycle_id == third
    assert effects == ("flagged",)
    assert "confirmed" not in effects
    assert "recovered" not in effects


def test_naive_window_start_raises() -> None:
    with pytest.raises(ValueError, match="window_start"):
        transition(
            _none(),
            "abnormal",
            LOW_CURRENT,
            LOW_CURRENT,
            CYCLE,
            datetime(2026, 9, 1, 4, 30),
            INTERVAL,
        )
