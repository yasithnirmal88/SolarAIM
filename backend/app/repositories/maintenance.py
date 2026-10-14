import uuid

from sqlalchemy import select

from app.models.application.maintenance import MaintenanceTask
from app.repositories.base import Repository


class MaintenanceRepository(Repository):
    def add(self, task: MaintenanceTask) -> MaintenanceTask:
        self._persist(task)
        return task

    def get(self, task_id: uuid.UUID) -> MaintenanceTask | None:
        return self._session.get(MaintenanceTask, task_id)

    def list_by_alert(self, alert_id: uuid.UUID) -> list[MaintenanceTask]:
        statement = (
            select(MaintenanceTask)
            .where(MaintenanceTask.alert_id == alert_id)
            .order_by(MaintenanceTask.created_at, MaintenanceTask.id)
        )
        return list(self._session.scalars(statement).all())

    def list_by_asset(
        self, asset_type: str, asset_id: uuid.UUID
    ) -> list[MaintenanceTask]:
        statement = (
            select(MaintenanceTask)
            .where(
                MaintenanceTask.asset_type == asset_type,
                MaintenanceTask.asset_id == asset_id,
            )
            .order_by(MaintenanceTask.created_at, MaintenanceTask.id)
        )
        return list(self._session.scalars(statement).all())

    def list_filtered(
        self,
        *,
        status: str | None = None,
        alert_id: uuid.UUID | None = None,
        asset_type: str | None = None,
        asset_id: uuid.UUID | None = None,
    ) -> list[MaintenanceTask]:
        statement = select(MaintenanceTask)
        if status is not None:
            statement = statement.where(MaintenanceTask.status == status)
        if alert_id is not None:
            statement = statement.where(MaintenanceTask.alert_id == alert_id)
        if asset_type is not None:
            statement = statement.where(MaintenanceTask.asset_type == asset_type)
        if asset_id is not None:
            statement = statement.where(MaintenanceTask.asset_id == asset_id)
        statement = statement.order_by(
            MaintenanceTask.created_at, MaintenanceTask.id
        )
        return list(self._session.scalars(statement).all())
