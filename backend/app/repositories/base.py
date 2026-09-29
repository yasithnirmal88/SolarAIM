from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


class RepositoryError(Exception):
    """Domain-neutral persistence failure."""


class Repository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _persist(self, instance: object) -> None:
        try:
            with self._session.begin_nested():
                self._session.add(instance)
                self._session.flush()
        except IntegrityError as exc:
            if instance in self._session:
                self._session.expunge(instance)
            raise RepositoryError("record conflicts with an existing row") from exc
