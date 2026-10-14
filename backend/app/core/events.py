"""Typed in-process events."""

import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ConfirmedAlertEvent:
    string_id: uuid.UUID
    fingerprint: str
    severity: str
    cycle_id: uuid.UUID
    first_detected_at: datetime
    confirmed_at: datetime
