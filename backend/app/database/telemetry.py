from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_telemetry_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(get_settings().telemetry_database_url)
    return _engine


def get_telemetry_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_telemetry_engine())
    return _session_factory


def telemetry_store_is_up() -> bool:
    with get_telemetry_engine().connect() as connection:
        connection.execute(text("SELECT 1"))
    return True
