from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_application_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(get_settings().application_database_url)
    return _engine


def get_application_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_application_engine())
    return _session_factory


def application_store_is_up() -> bool:
    with get_application_engine().connect() as connection:
        connection.execute(text("SELECT 1"))
    return True
