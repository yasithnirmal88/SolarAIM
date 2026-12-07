"""Report status text -> Northbound ``inverter_state`` code.

The codes and descriptions are the documented inverter state table that the
backend adapter also uses (ADR-0008, NBI Tables 5-1/5-2). FusionSolar's xlsx
export writes its own wording (``Standby :  no sunlight``), so the export
phrases seen in the plant's reports are listed explicitly. Anything else is
matched on normalised text; an unknown phrase becomes ``None`` and is counted.
"""

import re

INVERTER_STATES: dict[int, str] = {
    0: "Standby: initializing",
    1: "Standby: insulation resistance detecting",
    2: "Standby: irradiation detecting",
    3: "Standby: grid detecting",
    256: "Start",
    512: "Grid-connected",
    513: "Grid-connected: power limited",
    514: "Grid-connected: self-derating",
    768: "Shutdown: on fault",
    769: "Shutdown: on command",
    770: "Shutdown: OVGR",
    771: "Shutdown: communication interrupted",
    772: "Shutdown: power limited",
    773: "Shutdown: manual startup required",
    774: "Shutdown: DC switch disconnected",
    1025: "Grid scheduling: cosψ-P curve",
    1026: "Grid scheduling: Q-U curve",
    1280: "Ready for terminal test",
    1281: "Terminal testing...",
    1536: "Inspection in progress",
    1792: "AFCI self-check",
    2048: "I-V scanning",
    2304: "DC input detection",
    40960: "Standby: no irradiation",
    45056: "Communication interrupted (written by SmartLogger)",
    49152: "Loading... (written by SmartLogger)",
}

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def _norm(text: str) -> str:
    return _NON_ALNUM.sub(" ", text.lower()).strip()


# FusionSolar export wording -> code.
_EXPORT_ALIASES: dict[str, int] = {
    "grid connected": 512,
    "grid connected power limited": 513,
    "grid connected self derating": 514,
    "standby initialization": 0,
    "standby insulation resistance detection": 1,
    "standby sunlight detection": 2,
    "standby irradiation detection": 2,
    "standby grid detection": 3,
    "standby no sunlight": 40960,
    "starting": 256,
    "shutdown fault": 768,
    "shutdown command": 769,
    "shutdown communication interrupted": 771,
    "shutdown power limited": 772,
    "shutdown manual startup required": 773,
    "shutdown dc switch disconnected": 774,
    "communication interrupted": 45056,
    "loading": 49152,
}
_BY_DESCRIPTION = {_norm(text): code for code, text in INVERTER_STATES.items()}


def state_code(status_text: object) -> int | None:
    if not isinstance(status_text, str) or not status_text.strip():
        return None
    key = _norm(status_text)
    if key in _EXPORT_ALIASES:
        return _EXPORT_ALIASES[key]
    return _BY_DESCRIPTION.get(key)
