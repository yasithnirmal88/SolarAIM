"""Drive the mock through a cloud flag and a sustained half-current fault.

Run from ``backend/`` with the mock listening and ``SOURCE_ADAPTER=mock``::

    uv run python scripts/demo_two_cycle.py
    uv run python scripts/demo_two_cycle.py --start 2026-09-29T10:00:00+05:30

The clock is paused and jumped to the end of the last window so each fetch
sees the whole window. The chosen string is ``mdb1-inverter-01-pv01``.
Sequence, one cycle each:

1. Cloud at factor 0.40.
2. Clear cycle.
3. Gap cycle, with nothing injected.
4. Three cycles at factor 0.50.
5. The fault is deleted, then one clear cycle.

Whether a scaled reading flags, confirms, refreshes, or recovers depends
on that window's current against the baseline. The 2026-09-29 run is in
``docs/evidence/phase-05/demo-run.log``.

Re-ingesting a window with different values writes conflict rows, so the
script refuses when an ingestion cycle already overlaps the range and tells
you to pass ``--start`` on a later day.
"""

import argparse
import sys
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.database.application import get_application_session_factory  # noqa: E402
from app.database.telemetry import get_telemetry_session_factory  # noqa: E402
from app.models.application.alert import Alert  # noqa: E402
from app.models.application.anomaly import (  # noqa: E402
    AnomalyConfirmationState,
    AnomalyEvaluation,
)
from app.models.application.assets import Inverter, SolarString  # noqa: E402
from app.models.application.ingestion import IngestionCycle  # noqa: E402
from app.scheduler.jobs import run_ingestion_window  # noqa: E402
from app.services.ingestion.service import IngestionCycleResult  # noqa: E402
from app.sources.registry import get_source_client  # noqa: E402

DEFAULT_START = "2026-09-28T10:00:00+05:30"
INVERTER_CODE = "mdb1-inverter-01"
STRING_CODE = "mdb1-inverter-01-pv01"
CLOUD_FACTOR = 0.4
FAULT_FACTOR = 0.5
_StepKind = Literal["cloud", "clear", "gap", "fault", "recover"]


@dataclass(frozen=True, slots=True)
class _Step:
    label: str
    kind: _StepKind


# Cloud, the clear cycle that drops the flag, a gap, three fault cycles,
# then the clear cycle after the fault is removed.
_STEPS = (
    _Step("cloud", "cloud"),
    _Step("clear", "clear"),
    _Step("gap", "gap"),
    _Step("fault", "fault"),
    _Step("fault", "fault"),
    _Step("fault", "fault"),
    _Step("clear", "recover"),
)


@dataclass(frozen=True, slots=True)
class _Chosen:
    string_id: uuid.UUID
    code: str
    source_asset_id: str


def main() -> int:
    """Pause the mock, inject one cloud and one fault, and ingest each window."""
    sys.stdout.reconfigure(line_buffering=True)
    start = _parse_start(_parse_args().start)
    settings = get_settings()
    if settings.source_adapter != "mock":
        print(
            "SOURCE_ADAPTER must be mock for this demo "
            f"(it is {settings.source_adapter})",
            file=sys.stderr,
        )
        return 2

    interval = timedelta(minutes=settings.cycle_interval_minutes)
    windows = _windows(start, interval)
    demo_end = windows[-1][2]
    application = get_application_session_factory()()
    telemetry = get_telemetry_session_factory()()
    source = get_source_client(settings)
    try:
        chosen = _chosen_string(application)
        if chosen is None:
            print(
                f"monitored string {STRING_CODE} on {INVERTER_CODE} "
                "with a source asset id was not found. Run sync-assets.",
                file=sys.stderr,
            )
            return 2
        blocked = _overlapping(application, start, demo_end)
        if blocked:
            _print_blocked(start, demo_end, blocked)
            return 2
        with httpx.Client(
            base_url=settings.source_base_url.rstrip("/"),
            timeout=settings.source_timeout_seconds,
            trust_env=False,
        ) as client:
            fault_id = _arm_mock(client, chosen.source_asset_id, windows, demo_end)
            for index, (step, window_start, window_end) in enumerate(windows, start=1):
                if step.kind == "recover":
                    _send(client, "DELETE", f"/api/v1/control/faults/{fault_id}")
                    print(f"fault deleted id={fault_id}")
                result = run_ingestion_window(
                    application,
                    telemetry,
                    source,
                    settings,
                    window_start,
                )
                _print_step(
                    application,
                    chosen,
                    index,
                    step,
                    window_start,
                    window_end,
                    result,
                    start.tzinfo,
                )
                if result.status == "failed":
                    print(
                        "ingestion failed; later windows were not run",
                        file=sys.stderr,
                    )
                    return 1
    finally:
        closer = getattr(source, "close", None)
        if closer is not None:
            closer()
        application.close()
        telemetry.close()
    print("demo finished")
    return 0


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Show a cloud flag and a two-cycle fault through the mock."
    )
    parser.add_argument(
        "--start",
        default=DEFAULT_START,
        help=f"Timezone-aware start of the first window (default {DEFAULT_START})",
    )
    return parser.parse_args()


def _parse_start(text: str) -> datetime:
    try:
        start = datetime.fromisoformat(text)
    except ValueError:
        print(f"--start is not an ISO-8601 timestamp: {text}", file=sys.stderr)
        raise SystemExit(2) from None
    if start.tzinfo is None or start.utcoffset() is None:
        print("--start must include a timezone offset", file=sys.stderr)
        raise SystemExit(2)
    return start


def _windows(
    start: datetime, interval: timedelta
) -> list[tuple[_Step, datetime, datetime]]:
    rows: list[tuple[_Step, datetime, datetime]] = []
    for index, step in enumerate(_STEPS):
        window_start = start + index * interval
        rows.append((step, window_start, window_start + interval))
    return rows


def _chosen_string(session: Session) -> _Chosen | None:
    string = session.scalar(
        select(SolarString)
        .join(Inverter, SolarString.inverter_id == Inverter.id)
        .where(
            Inverter.code == INVERTER_CODE,
            SolarString.code == STRING_CODE,
            SolarString.monitored.is_(True),
            SolarString.source_asset_id.is_not(None),
        )
    )
    if string is None or not string.source_asset_id:
        return None
    return _Chosen(string.id, string.code, string.source_asset_id)


def _overlapping(
    session: Session, start: datetime, end: datetime
) -> list[IngestionCycle]:
    statement = (
        select(IngestionCycle)
        .where(
            IngestionCycle.window_start < end,
            IngestionCycle.window_end > start,
        )
        .order_by(IngestionCycle.window_start, IngestionCycle.started_at)
    )
    return list(session.scalars(statement).all())


def _print_blocked(
    start: datetime, end: datetime, cycles: list[IngestionCycle]
) -> None:
    print(
        "an ingestion cycle already covers this demo "
        f"({start.isoformat()} .. {end.isoformat()}). "
        "Pass --start on a later day.",
        file=sys.stderr,
    )
    for cycle in cycles:
        print(
            f"  existing status={cycle.status} "
            f"{cycle.window_start.isoformat()} .. {cycle.window_end.isoformat()}",
            file=sys.stderr,
        )


def _arm_mock(
    client: httpx.Client,
    source_asset_id: str,
    windows: list[tuple[_Step, datetime, datetime]],
    demo_end: datetime,
) -> str:
    """Pause the clock, then register the cloud and the half-current fault."""
    _send(
        client,
        "POST",
        "/api/v1/control/clock",
        {"speed": 0, "jump_to": demo_end.isoformat()},
    )
    print(f"clock paused jump_to={demo_end.isoformat()}")
    cloud_start, cloud_end = _span(windows, "cloud")
    cloud = _send(
        client,
        "POST",
        "/api/v1/control/cloud",
        {
            "string_ids": [source_asset_id],
            "factor": CLOUD_FACTOR,
            "from": cloud_start.isoformat(),
            "until": cloud_end.isoformat(),
        },
    )
    print(
        f"cloud id={cloud.get('id')} factor={CLOUD_FACTOR} "
        f"string={source_asset_id} "
        f"from={cloud_start.isoformat()} until={cloud_end.isoformat()}"
    )
    fault_start, fault_end = _span(windows, "fault")
    fault = _send(
        client,
        "POST",
        "/api/v1/control/faults",
        {
            "string_id": source_asset_id,
            "kind": "multiplier",
            "factor": FAULT_FACTOR,
            "from": fault_start.isoformat(),
            "until": fault_end.isoformat(),
        },
    )
    fault_id = fault.get("id")
    if not isinstance(fault_id, str) or not fault_id:
        print(f"mock fault response had no id: {fault}", file=sys.stderr)
        raise SystemExit(1)
    print(
        f"fault id={fault_id} kind=multiplier factor={FAULT_FACTOR} "
        f"string={source_asset_id} "
        f"from={fault_start.isoformat()} until={fault_end.isoformat()}"
    )
    return fault_id


def _span(
    windows: list[tuple[_Step, datetime, datetime]], kind: _StepKind
) -> tuple[datetime, datetime]:
    matched = [row for row in windows if row[0].kind == kind]
    return matched[0][1], matched[-1][2]


def _send(
    client: httpx.Client,
    method: str,
    path: str,
    body: Mapping[str, object] | None = None,
) -> dict[str, object]:
    try:
        response = client.request(method, path, json=body)
    except httpx.HTTPError as error:
        print(f"mock {method} {path} failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    if response.is_error:
        print(
            f"mock {method} {path} returned {response.status_code}: {response.text}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    if response.status_code == 204 or not response.content:
        return {}
    payload = response.json()
    if not isinstance(payload, dict):
        print(f"mock {method} {path} returned {payload!r}", file=sys.stderr)
        raise SystemExit(1)
    return payload


def _print_step(
    session: Session,
    chosen: _Chosen,
    index: int,
    step: _Step,
    window_start: datetime,
    window_end: datetime,
    result: IngestionCycleResult,
    zone: datetime.tzinfo,
) -> None:
    print(
        f"step={index} label={step.label} "
        f"window={_stamp(window_start, zone)}..{_stamp(window_end, zone)}"
    )
    print(
        f"  ingestion status={result.status} cycle_id={result.cycle_id} "
        f"received={result.readings_received} stored={result.readings_stored} "
        f"rejected={result.readings_rejected}"
    )
    if result.error_summary:
        print(f"  ingestion error={result.error_summary}")
    evaluation = session.scalar(
        select(AnomalyEvaluation).where(
            AnomalyEvaluation.string_id == chosen.string_id,
            AnomalyEvaluation.cycle_id == result.cycle_id,
        )
    )
    if evaluation is None:
        print(f"  evaluation string={chosen.code} none")
    else:
        _print_evaluation(chosen.code, evaluation)
    _print_states(session, chosen)
    _print_alerts(session, chosen, zone)


def _print_evaluation(code: str, evaluation: AnomalyEvaluation) -> None:
    print(
        f"  evaluation string={code} outcome={evaluation.outcome} "
        f"fingerprint={_text(evaluation.fingerprint)} "
        f"severity={_text(evaluation.severity)} "
        f"ratio={_num(evaluation.deviation_ratio)} "
        f"actual_a={_num(evaluation.actual_current_a)} "
        f"expected_a={_num(evaluation.expected_current_a)} "
        f"irradiance={_num(evaluation.irradiance_w_m2)} "
        f"reason={_text(evaluation.ineligibility_reason)}"
    )
    transitions = []
    if evaluation.context_json:
        raw = evaluation.context_json.get("transitions")
        if isinstance(raw, list):
            transitions = raw
    if not transitions:
        print("  transition none")
        return
    for row in transitions:
        print(
            "  transition "
            f"fingerprint={row.get('fingerprint')} "
            f"{row.get('from_state')} -> {row.get('to_state')} "
            f"count={row.get('consecutive_count')}"
        )


def _print_states(session: Session, chosen: _Chosen) -> None:
    states = session.scalars(
        select(AnomalyConfirmationState)
        .where(AnomalyConfirmationState.string_id == chosen.string_id)
        .order_by(AnomalyConfirmationState.fingerprint)
    ).all()
    if not states:
        print(f"  confirmation string={chosen.code} none")
        return
    for state in states:
        print(
            f"  confirmation string={chosen.code} "
            f"fingerprint={state.fingerprint} state={state.state} "
            f"count={state.consecutive_count}"
        )


def _print_alerts(session: Session, chosen: _Chosen, zone: datetime.tzinfo) -> None:
    alerts = session.scalars(
        select(Alert)
        .where(Alert.string_id == chosen.string_id)
        .order_by(Alert.confirmed_at, Alert.id)
    ).all()
    if not alerts:
        print(f"  alert string={chosen.code} none")
        return
    for alert in alerts:
        print(
            f"  alert string={chosen.code} id={alert.id} "
            f"status={alert.status} severity={alert.severity} "
            f"fingerprint={alert.fingerprint} "
            f"first_detected_at={_stamp(alert.first_detected_at, zone)} "
            f"confirmed_at={_stamp(alert.confirmed_at, zone)} "
            f"last_seen_at={_stamp(alert.last_seen_at, zone)} "
            f"recovered_at={_stamp(alert.recovered_at, zone)}"
        )


def _stamp(moment: datetime | None, zone: datetime.tzinfo) -> str:
    if moment is None:
        return "-"
    if zone is None:
        return moment.isoformat()
    return moment.astimezone(zone).isoformat()


def _num(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:.4f}"


def _text(value: str | None) -> str:
    if value is None or value == "":
        return "-"
    return value


if __name__ == "__main__":
    raise SystemExit(main())
