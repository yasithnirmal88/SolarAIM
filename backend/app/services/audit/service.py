"""Append audit rows. The caller owns the transaction."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.application.audit import AuditRecord
from app.repositories.audit import AuditRepository


class AuditService:
    def __init__(self, session: Session) -> None:
        self._audit = AuditRepository(session)

    def record(
        self,
        user_id: uuid.UUID | None,
        action: str,
        resource_type: str,
        resource_id: str,
        context: dict[str, Any],
    ) -> None:
        self._audit.append(
            AuditRecord(
                user_id=user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                context_json=context,
            )
        )