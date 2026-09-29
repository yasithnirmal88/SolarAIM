from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session, sessionmaker

from app.database.application import get_application_session_factory
from app.database.telemetry import get_telemetry_session_factory


@contextmanager
def _session(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_app_session() -> Iterator[Session]:
    with _session(get_application_session_factory()) as session:
        yield session


def get_telemetry_session() -> Iterator[Session]:
    with _session(get_telemetry_session_factory()) as session:
        yield session
