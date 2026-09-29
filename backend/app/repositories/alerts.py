import uuid

from sqlalchemy import select

from app.models.application.alert import Alert
from app.repositories.base import Repository

_ACTIVE_STATUSES = ("open", "acknowledged")


class AlertRepository(Repository):
    def add(self, alert: Alert) -> Alert:
        self._persist(alert)
        return alert

    def get(self, alert_id: uuid.UUID) -> Alert | None:
        return self._session.get(Alert, alert_id)

    def get_active(self, string_id: uuid.UUID, fingerprint: str) -> Alert | None:
        return self._session.scalar(
            select(Alert).where(
                Alert.string_id == string_id,
                Alert.fingerprint == fingerprint,
                Alert.status.in_(_ACTIVE_STATUSES),
            )
        )
