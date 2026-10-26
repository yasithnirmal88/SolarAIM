from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Provisional until Phase 6 closes the JWT decision: HS256, 12-hour access token.
_PROVISIONAL_JWT_ALGORITHM = "HS256"
_PROVISIONAL_JWT_EXPIRES_MINUTES = 12 * 60

_POSTGRES_SCHEMES = frozenset({"postgres", "postgresql", "postgresql+psycopg"})
_APP_ENVS = frozenset({"development", "test", "production"})
_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
_SOURCE_ADAPTERS = frozenset({"mock", "northbound", "fake"})


def _postgres_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in _POSTGRES_SCHEMES:
        raise ValueError("must be a postgresql URL")
    if parsed.hostname is None:
        raise ValueError("must include a host")
    if not parsed.path.lstrip("/"):
        raise ValueError("must include a database name")
    return value.strip()


def _http_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or parsed.hostname is None:
        raise ValueError("must be an http(s) URL")
    return value.strip()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"
    application_database_url: str
    telemetry_database_url: str
    source_adapter: str = "mock"
    source_base_url: str = "http://127.0.0.1:8001"
    # Provisional: HTTP timeout for the source adapter, in seconds.
    source_timeout_seconds: float = Field(default=10, gt=0)
    # Management-system origin. Empty unless SOURCE_ADAPTER=northbound.
    northbound_base_url: str = ""
    # API account name. The login field is userName.
    northbound_user_name: SecretStr = SecretStr("")
    # API account password. The login field is systemCode.
    northbound_system_code: SecretStr = SecretStr("")
    cycle_interval_minutes: int = Field(default=10, ge=1)
    # Provisional: string current above this, in amperes, is rejected.
    max_string_current_a: float = Field(default=30, gt=0)
    # Provisional: string voltage above this, in volts, is rejected.
    max_string_voltage_v: float = Field(default=1500, gt=0)
    # Provisional: nearest environment reading must fall within this many minutes.
    environment_match_tolerance_minutes: int = Field(default=10, ge=0)
    # Irradiance bucket width, in W/m2.
    baseline_irradiance_bucket_w_m2: int = Field(default=100, gt=0)
    # Minimum samples before a baseline cell is used.
    baseline_min_samples: int = Field(default=12, ge=1)
    # Provisional: ignore samples below this irradiance, in W/m2.
    baseline_min_irradiance_w_m2: float = Field(default=50, ge=0)
    # Provisional: trailing days of telemetry included in a baseline rebuild.
    baseline_window_days: int = Field(default=60, ge=1)
    # Provisional: local hour (0-23) for the nightly baseline rebuild.
    baseline_rebuild_hour_local: int = Field(default=2, ge=0, le=23)
    # Latest reading older than this many minutes before the window is stale.
    stale_tolerance_minutes: int = Field(default=15, ge=0)
    # Irradiance below this, in W/m2, is night.
    eval_min_irradiance_w_m2: float = Field(default=200, ge=0)
    # Current at or below this, in amperes, is treated as zero.
    zero_current_a: float = Field(default=0.2, ge=0)
    # Sibling median above this, in amperes, confirms zero current.
    zero_current_sibling_min_a: float = Field(default=1.0, ge=0)
    # Deviation ratio below this is low current.
    low_current_ratio: float = Field(default=0.60, gt=0)
    # Deviation ratio above this is high current.
    high_current_ratio: float = Field(default=1.40, gt=0)
    # Low-current ratio below this is high severity.
    low_current_high_severity_ratio: float = Field(default=0.50, gt=0)
    jwt_secret: SecretStr
    jwt_algorithm: str = _PROVISIONAL_JWT_ALGORITHM
    jwt_expires_minutes: int = Field(default=_PROVISIONAL_JWT_EXPIRES_MINUTES, ge=1)
    scheduler_enabled: bool = False
    # False keeps evaluations and confirmation states and does not publish
    # ConfirmedAlertEvent. Nothing turns this back on.
    alerts_enabled: bool = True
    # Empty host leaves delivery pending. Credentials stay out of logs.
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: SecretStr = SecretStr("")
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""
    # Dashboard origin used in alert links.
    frontend_base_url: str = "http://localhost:5173"
    # Comma-separated browser origins allowed to call the API.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @field_validator("app_env", mode="before")
    @classmethod
    def normalize_app_env(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip().lower()
        if value not in _APP_ENVS:
            raise ValueError("must be development, test, or production")
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip().upper()
        if value not in _LOG_LEVELS:
            raise ValueError("must be a standard log level")
        return value

    @field_validator("source_adapter", mode="before")
    @classmethod
    def normalize_source_adapter(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip().lower()
        if value not in _SOURCE_ADAPTERS:
            raise ValueError("must be mock, northbound, or fake")
        return value

    @field_validator("application_database_url", "telemetry_database_url")
    @classmethod
    def database_urls_must_be_postgresql(cls, value: str) -> str:
        return _postgres_url(value)

    @field_validator("source_base_url")
    @classmethod
    def source_base_url_must_be_http(cls, value: str) -> str:
        return _http_url(value)

    @field_validator("smtp_host", "smtp_from", mode="before")
    @classmethod
    def strip_smtp_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("frontend_base_url")
    @classmethod
    def frontend_base_url_must_be_http(cls, value: str) -> str:
        return _http_url(value).rstrip("/")

    @field_validator("northbound_base_url", mode="before")
    @classmethod
    def northbound_base_url_is_http_or_empty(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        stripped = value.strip()
        if not stripped:
            return ""
        return _http_url(stripped)

    @field_validator("jwt_secret")
    @classmethod
    def jwt_secret_must_not_be_blank(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("must not be blank")
        return value

    @field_validator("jwt_algorithm", mode="before")
    @classmethod
    def jwt_algorithm_must_be_named(cls, value: object) -> object:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("must be a named algorithm")
        algorithm = value.strip()
        if algorithm.lower() == "none":
            raise ValueError("must be a named algorithm")
        return algorithm.upper()


def get_settings() -> Settings:
    return Settings()


def cors_origin_list(origins: str) -> list[str]:
    return [item.strip() for item in origins.split(",") if item.strip()]
