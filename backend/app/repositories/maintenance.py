import uuid
from collections.abc import Sequence

from sqlalchemy import and_, func, or_, select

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

    def list_for_plant_assets(
        self,
        plant_id: uuid.UUID,
        inverter_ids: Sequence[uuid.UUID],
        string_ids: Sequence[uuid.UUID],
        panel_ids: Sequence[uuid.UUID],
        *,
        status: str | None,
        limit: int,
        offset: int,
    ) -> list[MaintenanceTask]:
        """Newest ``created_at`` first, among assets that belong to the plant."""
        statement = (
            select(MaintenanceTask)
            .where(
                _plant_membership(
                    plant_id, inverter_ids, string_ids, panel_ids, status
                )
            )
            .order_by(MaintenanceTask.created_at.desc(), MaintenanceTask.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.scalars(statement).all())

    def count_for_plant_assets(
        self,
        plant_id: uuid.UUID,
        inverter_ids: Sequence[uuid.UUID],
        string_ids: Sequence[uuid.UUID],
        panel_ids: Sequence[uuid.UUID],
        *,
        status: str | None,
    ) -> int:
        count = self._session.scalar(
            select(func.count())
            .select_from(MaintenanceTask)
            .where(
                _plant_membership(
                    plant_id, inverter_ids, string_ids, panel_ids, status
                )
            )
        )
        return 0 if count is None else int(count)


def _plant_membership(
    plant_id: uuid.UUID,
    inverter_ids: Sequence[uuid.UUID],
    string_ids: Sequence[uuid.UUID],
    panel_ids: Sequence[uuid.UUID],
    status: str | None,
):
    clauses = [
        and_(
            MaintenanceTask.asset_type == "plant",
            MaintenanceTask.asset_id == plant_id,
        )
    ]
    for asset_type, asset_ids in (
        ("inverter", inverter_ids),
        ("string", string_ids),
        ("panel", panel_ids),
    ):
        if not asset_ids:
            continue
        clauses.append(
            and_(
                MaintenanceTask.asset_type == asset_type,
                MaintenanceTask.asset_id.in_(tuple(asset_ids)),
            )
        )
    membership = or_(*clauses)
    if status is None:
        return membership
    return and_(membership, MaintenanceTask.status == status)
