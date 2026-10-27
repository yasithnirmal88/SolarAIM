"""Allow-listed configuration reads and writes.

Live detection, baseline, and ingestion numbers stay on the process
``Settings`` object. ``inverter_status_map`` stays in ``system_configuration``.
Secret and infrastructure keys are never written.
"""

import logging
import uuid
from fnmatch import fnmatchcase
from typing import Annotated, Any

from pydantic import TypeAdapter, ValidationError as PydanticValidationError
from pydantic.fields import FieldInfo
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationError
from app.database.application import get_application_session_factory
from app.repositories.configuration import ConfigurationRepository
from app.services.audit.service import AuditService
from app.services.economics.config import (
    CATEGORY as ECONOMICS_CATEGORY,
    ECONOMICS_KEYS,
    economics_default,
    prepare_economics_value,
)
from app.services.ingestion.normalization import (
    INGESTION_CATEGORY,
    INVERTER_STATUS_MAP_KEY,
    inverter_status_map,
)
from app.services.notifications.config import (
    CATEGORY as NOTIFICATION_CATEGORY,
    NOTIFICATION_KEYS,
    notification_default,
    prepare_notification_value,
)

logger = logging.getLogger(__name__)

_DETECTION_KEYS = (
    "stale_tolerance_minutes",
    "environment_match_tolerance_minutes",
    "eval_min_irradiance_w_m2",
    "zero_current_a",
    "zero_current_sibling_min_a",
    "low_current_ratio",
    "high_current_ratio",
    "low_current_high_severity_ratio",
    "cycle_interval_minutes",
)
_BASELINE_KEYS = (
    "baseline_irradiance_bucket_w_m2",
    "baseline_min_samples",
    "baseline_min_irradiance_w_m2",
    "baseline_window_days",
    "baseline_rebuild_hour_local",
)
_INGESTION_KEYS = (
    INVERTER_STATUS_MAP_KEY,
    "max_string_current_a",
    "max_string_voltage_v",
)
_ALLOWED: dict[str, tuple[str, ...]] = {
    "detection": _DETECTION_KEYS,
    "baseline": _BASELINE_KEYS,
    "ingestion": _INGESTION_KEYS,
    NOTIFICATION_CATEGORY: NOTIFICATION_KEYS,
    ECONOMICS_CATEGORY: ECONOMICS_KEYS,
}
_SECRET_PATTERNS = ("*secret*", "*password*", "*token*")
_DENIED_KEYS = frozenset(
    {
        "confirmation_cycles",
        "app_env",
        "scheduler_enabled",
        "application_database_url",
        "telemetry_database_url",
    }
)


def overlay_settings(settings: Settings) -> None:
    """Copy stored allow-listed values onto ``settings``.

    A missing table or a down database leaves the env defaults in place.
    """
    try:
        session = get_application_session_factory()()
    except Exception as error:
        logger.warning(
            "configuration overlay skipped error=%s", type(error).__name__
        )
        return
    try:
        ConfigurationService(session).apply(settings)
    except Exception as error:
        logger.warning(
            "configuration overlay skipped error=%s", type(error).__name__
        )
    finally:
        session.close()


class ConfigurationService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._configuration = ConfigurationRepository(session)
        self._audit = AuditService(session)

    def apply(self, settings: Settings) -> None:
        """Overlay stored allow-listed settings. Does not commit."""
        for category, keys in _ALLOWED.items():
            for key in keys:
                if key not in Settings.model_fields:
                    continue
                row = self._configuration.get(category, key)
                if row is None:
                    continue
                try:
                    coerced = _coerce_setting(key, row.value_json)
                except ValidationError:
                    logger.warning(
                        "configuration overlay skipped category=%s key=%s",
                        category,
                        key,
                    )
                    continue
                setattr(settings, key, coerced)

    def read_category(
        self, category: str, settings: Settings
    ) -> list[tuple[str, Any]]:
        _require_category(category)
        return [
            (key, self._current(key, settings)) for key in _ALLOWED[category]
        ]

    def update(
        self,
        category: str,
        key: str,
        value: Any,
        user_id: uuid.UUID,
        settings: Settings,
    ) -> Any:
        _require_category(category)
        if _is_rejected(key):
            raise ValidationError("configuration key is not allowed")
        if key not in _ALLOWED[category]:
            raise NotFoundError(f"configuration key {key} does not exist")
        stored = _prepare(key, value)
        previous = self._current(key, settings)
        try:
            self._configuration.upsert(category, key, stored)
            self._audit.record(
                user_id,
                "configuration.update",
                "configuration",
                f"{category}/{key}",
                {
                    "category": category,
                    "key": key,
                    "from_value": previous,
                    "to_value": stored,
                },
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        if key in Settings.model_fields:
            setattr(settings, key, stored)
        return stored

    def _current(self, key: str, settings: Settings) -> Any:
        if key == INVERTER_STATUS_MAP_KEY:
            return self._status_map()
        if key in NOTIFICATION_KEYS:
            return self._notification_value(key)
        if key in ECONOMICS_KEYS:
            return self.economics_value(key)
        return getattr(settings, key)

    def economics_value(self, key: str) -> float | None:
        """The stored tariff or capacity, or ``None`` when unset or unreadable."""
        row = self._configuration.get(ECONOMICS_CATEGORY, key)
        if row is None:
            return economics_default(key)
        try:
            return prepare_economics_value(key, row.value_json)
        except ValidationError:
            logger.warning("economics configuration ignored key=%s", key)
            return economics_default(key)

    def _notification_value(self, key: str) -> Any:
        row = self._configuration.get(NOTIFICATION_CATEGORY, key)
        if row is None:
            return notification_default(key)
        try:
            return prepare_notification_value(key, row.value_json)
        except ValidationError:
            logger.warning("notification configuration ignored key=%s", key)
            return notification_default(key)

    def _status_map(self) -> dict[str, str]:
        row = self._configuration.get(INGESTION_CATEGORY, INVERTER_STATUS_MAP_KEY)
        stored = None if row is None else row.value_json
        return dict(inverter_status_map(stored))


def _require_category(category: str) -> None:
    if category not in _ALLOWED:
        raise NotFoundError(
            f"configuration category {category} does not exist"
        )


def _is_rejected(key: str) -> bool:
    folded = key.casefold()
    if any(fnmatchcase(folded, pattern) for pattern in _SECRET_PATTERNS):
        return True
    if folded in _DENIED_KEYS:
        return True
    if folded.startswith("source_") or folded.startswith("jwt_"):
        return True
    return False


def _prepare(key: str, value: Any) -> Any:
    if key == INVERTER_STATUS_MAP_KEY:
        return _status_map_value(value)
    if key in NOTIFICATION_KEYS:
        return prepare_notification_value(key, value)
    if key in ECONOMICS_KEYS:
        return prepare_economics_value(key, value)
    return _coerce_setting(key, value)


def _coerce_setting(key: str, value: Any) -> Any:
    field = Settings.model_fields[key]
    try:
        return _adapter(field).validate_python(value)
    except PydanticValidationError as exc:
        raise ValidationError("configuration value is not valid") from exc


def _adapter(field: FieldInfo) -> TypeAdapter[Any]:
    annotation = field.annotation
    if field.metadata:
        annotation = Annotated[annotation, *field.metadata]
    return TypeAdapter(annotation)


def _status_map_value(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValidationError("configuration value is not valid")
    if any(
        not isinstance(label, str) or not isinstance(status, str)
        for label, status in value.items()
    ):
        raise ValidationError("configuration value is not valid")
    return dict(value)
