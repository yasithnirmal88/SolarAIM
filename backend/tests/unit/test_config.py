import pytest
from pydantic import ValidationError

from app.core.config import Settings, cors_origin_list


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "application_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_app"
        ),
        "telemetry_database_url": (
            "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_telemetry"
        ),
        "jwt_secret": "test-jwt-secret",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_valid_settings_use_provisional_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "APP_ENV",
        "LOG_LEVEL",
        "SOURCE_ADAPTER",
        "SOURCE_BASE_URL",
        "SOURCE_TIMEOUT_SECONDS",
        "CYCLE_INTERVAL_MINUTES",
        "MAX_STRING_CURRENT_A",
        "MAX_STRING_VOLTAGE_V",
        "ENVIRONMENT_MATCH_TOLERANCE_MINUTES",
        "BASELINE_IRRADIANCE_BUCKET_W_M2",
        "BASELINE_MIN_SAMPLES",
        "BASELINE_MIN_IRRADIANCE_W_M2",
        "BASELINE_WINDOW_DAYS",
        "BASELINE_REBUILD_HOUR_LOCAL",
        "JWT_ALGORITHM",
        "JWT_EXPIRES_MINUTES",
        "SCHEDULER_ENABLED",
        "ALERTS_ENABLED",
        "SMTP_HOST",
        "SMTP_PORT",
        "SMTP_USER",
        "SMTP_PASSWORD",
        "SMTP_FROM",
        "FRONTEND_BASE_URL",
        "CORS_ORIGINS",
        "NORTHBOUND_BASE_URL",
        "NORTHBOUND_USER_NAME",
        "NORTHBOUND_SYSTEM_CODE",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = _settings()

    assert settings.app_env == "development"
    assert settings.log_level == "INFO"
    assert settings.source_adapter == "mock"
    assert settings.source_base_url == "http://127.0.0.1:8001"
    assert settings.source_timeout_seconds == 10
    assert settings.northbound_base_url == ""
    assert settings.northbound_user_name.get_secret_value() == ""
    assert settings.northbound_system_code.get_secret_value() == ""
    assert settings.cycle_interval_minutes == 10
    assert settings.max_string_current_a == 30
    assert settings.max_string_voltage_v == 1500
    assert settings.environment_match_tolerance_minutes == 10
    assert settings.baseline_irradiance_bucket_w_m2 == 100
    assert settings.baseline_min_samples == 12
    assert settings.baseline_min_irradiance_w_m2 == 50
    assert settings.baseline_window_days == 60
    assert settings.baseline_rebuild_hour_local == 2
    assert settings.jwt_algorithm == "HS256"
    assert settings.jwt_expires_minutes == 720
    assert settings.scheduler_enabled is False
    assert settings.alerts_enabled is True
    assert settings.smtp_host == ""
    assert settings.smtp_port == 587
    assert settings.smtp_user.get_secret_value() == ""
    assert settings.smtp_password.get_secret_value() == ""
    assert settings.smtp_from == ""
    assert settings.frontend_base_url == "http://localhost:5173"
    assert settings.cors_origins == (
        "http://localhost:5173,http://127.0.0.1:5173"
    )
    assert cors_origin_list(settings.cors_origins) == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    assert (
        settings.application_database_url
        == "postgresql+psycopg://solaraim:solaraim@localhost:5432/solaraim_app"
    )


def test_missing_required_values_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "APPLICATION_DATABASE_URL",
        "TELEMETRY_DATABASE_URL",
        "JWT_SECRET",
    ):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("application_database_url", "mysql://localhost/solaraim_app"),
        ("application_database_url", "postgresql+psycopg://localhost"),
        ("telemetry_database_url", "not-a-url"),
        ("app_env", "staging"),
        ("log_level", "verbose"),
        ("source_adapter", "huawei"),
        ("source_base_url", "not-a-url"),
        ("northbound_base_url", "not-a-url"),
        ("northbound_base_url", "ftp://nbi.example.test"),
        ("source_timeout_seconds", 0),
        ("source_timeout_seconds", -1),
        ("cycle_interval_minutes", 0),
        ("cycle_interval_minutes", -5),
        ("max_string_current_a", 0),
        ("max_string_current_a", -1),
        ("max_string_voltage_v", 0),
        ("max_string_voltage_v", -1),
        ("environment_match_tolerance_minutes", -1),
        ("baseline_irradiance_bucket_w_m2", 0),
        ("baseline_irradiance_bucket_w_m2", -1),
        ("baseline_min_samples", 0),
        ("baseline_min_irradiance_w_m2", -1),
        ("baseline_window_days", 0),
        ("baseline_rebuild_hour_local", -1),
        ("baseline_rebuild_hour_local", 24),
        ("jwt_secret", "   "),
        ("jwt_algorithm", "none"),
        ("jwt_algorithm", ""),
        ("jwt_expires_minutes", 0),
        ("smtp_port", 0),
        ("smtp_port", 65536),
        ("frontend_base_url", "not-a-url"),
    ],
)
def test_invalid_values_fail(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _settings(**{field: value})
