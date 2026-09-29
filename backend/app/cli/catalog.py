"""Demo plant catalog.

Asset ids are ``uuid5(NAMESPACE, code)`` so the same code is the same id in
every environment. String codes follow the data-source contract
(``<inverter code>-pv<nn>`` for ``pv01``..``pv28``). Two panels per string
are a placeholder topology, not a surveyed layout.
"""

import math
import uuid

NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://solaraim.local/assets")

PLANT_CODE = "vallibel-dolahena-plant-1"
PLANT_NAME = "Vallibel Dolahena - Plant 1"
PLANT_TIMEZONE = "Asia/Colombo"
SOURCE_KEY = "mock"
LOGGER_CODE = "mdb1"
INVERTER_CODES = ("mdb1-inverter-01", "mdb1-inverter-02")
STRINGS_PER_INVERTER = 28
PANELS_PER_STRING = 2
MASTER_USERNAME = "master"


def stable_id(code: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, code)


def user_id(username: str) -> uuid.UUID:
    return stable_id(f"user:{username}")


def mppt_group(input_index: int) -> int:
    return math.ceil(input_index / 4)


def string_code(inverter_code: str, input_index: int) -> str:
    return f"{inverter_code}-pv{input_index:02d}"


def string_source_asset_id(inverter_code: str, input_index: int) -> str:
    return f"{inverter_code}:PV{input_index}"


def panel_code(owning_string_code: str, position: int) -> str:
    return f"{owning_string_code}-panel-{position:02d}"
