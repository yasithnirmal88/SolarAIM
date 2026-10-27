"""Economics configuration stored in system_configuration.

Both values are unset (null) by default. Nothing is assumed: without a tariff
no money figure is shown, and without the DC capacity no PR is computed.
"""

import math
from typing import Any

from app.core.errors import ValidationError

CATEGORY = "economics"
TARIFF = "tariff_lkr_per_kwh"
DC_CAPACITY = "dc_capacity_kwp"
ECONOMICS_KEYS = (TARIFF, DC_CAPACITY)

_MAX = {TARIFF: 100_000.0, DC_CAPACITY: 10_000_000.0}


def economics_default(key: str) -> Any:
    if key in ECONOMICS_KEYS:
        return None
    raise ValidationError("configuration value is not valid")


def prepare_economics_value(key: str, value: Any) -> float | None:
    """``None`` clears the value; otherwise a positive finite number below the key's ceiling."""
    if key not in ECONOMICS_KEYS:
        raise ValidationError("configuration value is not valid")
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError("configuration value is not valid")
    number = float(value)
    if not math.isfinite(number) or number <= 0 or number > _MAX[key]:
        raise ValidationError("configuration value is not valid")
    return number
