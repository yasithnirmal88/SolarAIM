import pytest
from pydantic import ValidationError

from mock_fusionsolar.settings import Settings

_SETTING_NAMES = (
    "REPORTS_DIR",
    "PLANT_TIMEZONE",
    "DEFAULT_CLOCK_SPEED",
    "REPLAY_START",
    "UNMONITORED_HINT_MAX_CURRENT_A",
)


def _clear_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in _SETTING_NAMES:
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize("speed", ["0", "1", "12", "60"])
def test_clock_speed_accepts_environment_text(
    speed: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_settings_env(monkeypatch)
    monkeypatch.setenv("DEFAULT_CLOCK_SPEED", speed)

    settings = Settings(_env_file=None)

    assert settings.default_clock_speed == int(speed)


def test_clock_speed_rejects_a_speed_outside_the_allowed_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_settings_env(monkeypatch)
    monkeypatch.setenv("DEFAULT_CLOCK_SPEED", "2")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_blank_replay_start_is_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_settings_env(monkeypatch)
    monkeypatch.setenv("REPLAY_START", "  ")

    settings = Settings(_env_file=None)

    assert settings.replay_start is None


def test_plant_timezone_must_be_iana(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_settings_env(monkeypatch)
    monkeypatch.setenv("PLANT_TIMEZONE", "Mars/Olympus")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
