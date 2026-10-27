"""Maintenance task CRUD and status transitions. Every action commits with audit."""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from app.core.errors import InvalidTransitionError, NotFoundError, ValidationError
from app.models.application.maintenance import MaintenanceTask
from app.repositories.alerts import AlertRepository
from app.repositories.assets import AssetRepository
from app.repositories.maintenance import MaintenanceRepository
from app.services.audit.service import AuditService

_OPEN = "open"
_IN_PROGRESS = "in_progress"
_COMPLETED = "completed"
_ASSET_TYPES = frozenset({"plant", "inverter", "string", "panel"})


@dataclass(frozen=True)
class MaintenancePage:
    items: list[MaintenanceTask]
    total: int
    limit: int
    offset: int


class MaintenanceService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._tasks = MaintenanceRepository(session)
        self._alerts = AlertRepository(session)
        self._assets = AssetRepository(session)
        self._audit = AuditService(session)

    def create_from_alert(
        self,
        alert_id: uuid.UUID,
        user_id: uuid.UUID,
        title: str,
        description: str | None = None,
        assignee: str | None = None,
        due_date: date | None = None,
    ) -> MaintenanceTask:
        alert = self._alerts.get(alert_id)
        if alert is None:
            raise NotFoundError(f"alert {alert_id} does not exist")
        task = MaintenanceTask(
            asset_type="string",
            asset_id=alert.string_id,
            alert_id=alert_id,
            title=title,
            description=description,
            assignee=assignee,
            due_date=due_date,
            status=_OPEN,
        )
        self._tasks.add(task)
        self._audit.record(
            user_id,
            "maintenance.create",
            "maintenance_task",
            str(task.id),
            {"to_status": _OPEN, "alert_id": str(alert_id)},
        )
        self._session.commit()
        return task

    def create_for_asset(
        self,
        asset_type: str,
        asset_id: uuid.UUID,
        user_id: uuid.UUID,
        title: str,
        description: str | None = None,
        assignee: str | None = None,
        due_date: date | None = None,
    ) -> MaintenanceTask:
        if asset_type not in _ASSET_TYPES:
            raise ValidationError(f"unknown asset type {asset_type}")
        self._require_asset(asset_type, asset_id)
        task = MaintenanceTask(
            asset_type=asset_type,
            asset_id=asset_id,
            alert_id=None,
            title=title,
            description=description,
            assignee=assignee,
            due_date=due_date,
            status=_OPEN,
        )
        self._tasks.add(task)
        self._audit.record(
            user_id,
            "maintenance.create",
            "maintenance_task",
            str(task.id),
            {
                "to_status": _OPEN,
                "asset_type": asset_type,
                "asset_id": str(asset_id),
            },
        )
        self._session.commit()
        return task

    def start(self, task_id: uuid.UUID, user_id: uuid.UUID) -> MaintenanceTask:
        task = self._require(task_id)
        if task.status != _OPEN:
            raise InvalidTransitionError(
                f"cannot start a maintenance task that is {task.status}"
            )
        task.status = _IN_PROGRESS
        self._audit.record(
            user_id,
            "maintenance.start",
            "maintenance_task",
            str(task.id),
            {"from_status": _OPEN, "to_status": _IN_PROGRESS},
        )
        self._session.commit()
        return task

    def complete(
        self, task_id: uuid.UUID, user_id: uuid.UUID, note: str
    ) -> MaintenanceTask:
        if note.strip() == "":
            raise ValidationError("completion note is required")
        task = self._require(task_id)
        if task.status not in (_OPEN, _IN_PROGRESS):
            raise InvalidTransitionError(
                f"cannot complete a maintenance task that is {task.status}"
            )
        from_status = task.status
        task.status = _COMPLETED
        task.completion_note = note
        self._audit.record(
            user_id,
            "maintenance.complete",
            "maintenance_task",
            str(task.id),
            {
                "from_status": from_status,
                "to_status": _COMPLETED,
                "note": note,
            },
        )
        self._session.commit()
        return task

    def list(
        self,
        *,
        status: str | None = None,
        alert_id: uuid.UUID | None = None,
        asset_type: str | None = None,
        asset_id: uuid.UUID | None = None,
    ) -> list[MaintenanceTask]:
        return self._tasks.list_filtered(
            status=status,
            alert_id=alert_id,
            asset_type=asset_type,
            asset_id=asset_id,
        )

    def get(self, task_id: uuid.UUID) -> MaintenanceTask:
        return self._require(task_id)

    def list_for_plant(
        self,
        plant_id: uuid.UUID,
        *,
        status: str | None = None,
        limit: int,
        offset: int,
    ) -> MaintenancePage:
        """Tasks whose asset belongs to the plant, newest ``created_at`` first."""
        if self._assets.get_plant(plant_id) is None:
            raise NotFoundError(f"plant {plant_id} does not exist")
        inverter_ids = [row.id for row in self._assets.list_inverters(plant_id)]
        string_ids = [
            row.id for row in self._assets.list_strings_for_plant(plant_id)
        ]
        panel_ids = self._assets.list_panel_ids_for_plant(plant_id)
        chosen = _optional(status)
        return MaintenancePage(
            items=self._tasks.list_for_plant_assets(
                plant_id,
                inverter_ids,
                string_ids,
                panel_ids,
                status=chosen,
                limit=limit,
                offset=offset,
            ),
            total=self._tasks.count_for_plant_assets(
                plant_id,
                inverter_ids,
                string_ids,
                panel_ids,
                status=chosen,
            ),
            limit=limit,
            offset=offset,
        )

    def _require(self, task_id: uuid.UUID) -> MaintenanceTask:
        task = self._tasks.get(task_id)
        if task is None:
            raise NotFoundError(f"maintenance task {task_id} does not exist")
        return task

    def _require_asset(self, asset_type: str, asset_id: uuid.UUID) -> None:
        exists = {
            "plant": self._assets.get_plant(asset_id),
            "inverter": self._assets.get_inverter(asset_id),
            "string": self._assets.get_string(asset_id),
            "panel": self._assets.get_panel(asset_id),
        }[asset_type]
        if exists is None:
            raise NotFoundError(f"{asset_type} {asset_id} does not exist")


def _optional(value: str | None) -> str | None:
    if value is None:
        return None
    chosen = value.strip()
    if chosen == "":
        return None
    return chosen
