import uuid

from sqlalchemy import event, select

from app.models.application.audit import AuditRecord
from app.repositories.base import Repository, RepositoryError


def _reject_audit_mutation(*_args: object) -> None:
    raise RepositoryError("audit records are append-only")


def _register_audit_immutability() -> None:
    for identifier in ("before_update", "before_delete"):
        if not event.contains(AuditRecord, identifier, _reject_audit_mutation):
            event.listen(AuditRecord, identifier, _reject_audit_mutation)


_register_audit_immutability()


class AuditRepository(Repository):
    def append(self, record: AuditRecord) -> AuditRecord:
        self._persist(record)
        return record

    def get(self, record_id: uuid.UUID) -> AuditRecord | None:
        return self._session.get(AuditRecord, record_id)

    def list_by_resource(
        self, resource_type: str, resource_id: str
    ) -> list[AuditRecord]:
        statement = (
            select(AuditRecord)
            .where(
                AuditRecord.resource_type == resource_type,
                AuditRecord.resource_id == resource_id,
            )
            .order_by(AuditRecord.occurred_at, AuditRecord.id)
        )
        return list(self._session.scalars(statement).all())
