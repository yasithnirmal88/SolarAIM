import os
from pathlib import Path

# Compose publishes 5432 unless infra/.env sets POSTGRES_PORT.
_DEFAULT_PORT = "5432"


def _database_port() -> str:
    port = os.environ.get("POSTGRES_PORT")
    if port:
        return port
    env_file = Path(__file__).resolve().parents[2] / "infra" / ".env"
    if not env_file.is_file():
        return _DEFAULT_PORT
    for line in env_file.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.partition("=")
        if separator and name.strip() == "POSTGRES_PORT" and value.strip():
            return value.strip()
    return _DEFAULT_PORT


_PORT = _database_port()
APPLICATION_DATABASE_URL = (
    "postgresql+psycopg://solaraim:solaraim@localhost:"
    f"{_PORT}/solaraim_app_test"
)
TELEMETRY_DATABASE_URL = (
    "postgresql+psycopg://solaraim:solaraim@localhost:"
    f"{_PORT}/solaraim_telemetry_test"
)

os.environ["APPLICATION_DATABASE_URL"] = APPLICATION_DATABASE_URL
os.environ["TELEMETRY_DATABASE_URL"] = TELEMETRY_DATABASE_URL
os.environ.setdefault("JWT_SECRET", "test-jwt-secret")
