import logging

import pytest

from app.core.config import Settings
from app.core.logging import configure_logging


def _settings(database_password: str, jwt_secret: str) -> Settings:
    return Settings(
        _env_file=None,
        application_database_url=(
            f"postgresql+psycopg://solaraim:{database_password}"
            "@localhost:5432/solaraim_app"
        ),
        telemetry_database_url=(
            "postgresql+psycopg://solaraim:telemetry-password"
            "@localhost:5432/solaraim_telemetry"
        ),
        jwt_secret=jwt_secret,
    )


def test_logs_never_contain_the_password(
    capsys: pytest.CaptureFixture[str],
) -> None:
    database_password = "db-password-should-not-leak"
    jwt_secret = "jwt-secret-should-not-leak"
    settings = _settings(database_password, jwt_secret)
    root = logging.getLogger()
    previous_handlers = list(root.handlers)
    previous_level = root.level
    try:
        configure_logging(settings)
        logging.getLogger("solaraim.test").info(
            "connecting to %s and %s with secret %s",
            settings.application_database_url,
            settings.telemetry_database_url,
            jwt_secret,
        )
        captured = capsys.readouterr()
    finally:
        root.handlers = previous_handlers
        root.setLevel(previous_level)

    rendered = captured.out + captured.err
    assert "INFO" in rendered
    assert "solaraim.test" in rendered
    assert database_password not in rendered
    assert jwt_secret not in rendered
    assert "telemetry-password" not in rendered
