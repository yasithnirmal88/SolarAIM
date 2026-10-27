"""Evaluate one ingestion cycle and apply the two-cycle confirmation rule.

Only ``succeeded`` and ``partial`` cycles whose window is exactly one cycle
interval are evaluated, and each only once. A window that starts before the
latest evaluated window for that source is skipped, so a repeated or older
run cannot move confirmation. Every string of every active plant
gets one evaluation. One application transaction covers the whole cycle; any
error rolls it back, including errors raised by event handlers. When
``alerts_enabled`` is false, those rows are still stored and
``ConfirmedAlertEvent`` is not published.
"""

import math
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal, Protocol

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.events import ConfirmedAlertEvent
from app.models.application.anomaly import (
    AnomalyConfirmationState,
    AnomalyEvaluation,
)
from app.models.application.assets import Inverter, Plant, SolarString
from app.models.application.ingestion import IngestionCycle
from app.repositories.alerts import AlertRepository
from app.repositories.anomaly import AnomalyRepository
from app.repositories.assets import AssetRepository
from app.repositories.ingestion_cycles import (
    CycleWindow,
    IngestionCycleRepository,
)
from app.repositories.telemetry import TelemetryRepository
from app.services.analysis.confirmation import (
    CycleOutcome,
    Effect,
    StateSnapshot,
    transition,
)
from app.services.analysis.evaluator import (
    CycleReading,
    Eligible,
    EvaluationOutcome,
    Ineligible,
    eligibility,
    outcome,
)
from app.services.baseline.lookup import (
    BaselineLookup,
    ExpectedCurrent,
    InsufficientBaseline,
)

_EVALUABLE_STATUSES = ("succeeded", "partial")


class EventPublisher(Protocol):
    def publish(self, event: ConfirmedAlertEvent) -> None: ...


class AlertActions(Protocol):
    def refresh(
        self,
        string_id: uuid.UUID,
        fingerprint: str,
        seen_at: datetime,
        severity: str,
    ) -> None: ...

    def mark_recovered(
        self, string_id: uuid.UUID, fingerprint: str, at: datetime
    ) -> None: ...


@dataclass(frozen=True)
class CycleEvaluationResult:
    cycle_id: uuid.UUID
    status: Literal["evaluated", "skipped"]
    skip_reason: str | None = None
    normal: int = 0
    abnormal: int = 0
    ineligible: int = 0
    flags: int = 0
    confirmations: int = 0
    refreshes: int = 0
    recoveries: int = 0


@dataclass(frozen=True)
class _Verdict:
    solar_string: SolarString
    eligibility: Eligible | Ineligible
    outcome: EvaluationOutcome | None

    @property
    def kind(self) -> CycleOutcome:
        if self.outcome is None:
            return "ineligible"
        return self.outcome.outcome

    @property
    def fingerprint(self) -> str | None:
        return None if self.outcome is None else self.outcome.fingerprint


class AnalysisService:
    def __init__(
        self,
        application_session: Session,
        telemetry_session: Session,
        settings: Settings,
        dispatcher: EventPublisher,
        alerts: AlertActions,
    ) -> None:
        self._application = application_session
        self._settings = settings
        self._dispatcher = dispatcher
        self._alerts = alerts
        self._assets = AssetRepository(application_session)
        self._cycles = IngestionCycleRepository(application_session)
        self._anomaly = AnomalyRepository(application_session)
        self._alert_reads = AlertRepository(application_session)
        self._telemetry = TelemetryRepository(telemetry_session)
        self._interval = timedelta(minutes=settings.cycle_interval_minutes)

    def evaluate_cycle(self, cycle_id: uuid.UUID) -> CycleEvaluationResult:
        cycle = self._cycles.get(cycle_id)
        if cycle is None:
            raise ValueError(f"ingestion cycle {cycle_id} does not exist")
        skip_reason = self._skip_reason(cycle)
        if skip_reason is not None:
            return CycleEvaluationResult(cycle.id, "skipped", skip_reason)

        counts: dict[str, int] = dict.fromkeys(
            (
                "normal",
                "abnormal",
                "ineligible",
                "flags",
                "confirmations",
                "refreshes",
                "recoveries",
            ),
            0,
        )
        try:
            for plant in self._assets.list_plants():
                if plant.active:
                    self._evaluate_plant(plant, cycle, counts)
            self._application.commit()
        except Exception:
            self._application.rollback()
            raise
        return CycleEvaluationResult(cycle.id, "evaluated", None, **counts)

    def _skip_reason(self, cycle: IngestionCycle) -> str | None:
        if cycle.status not in _EVALUABLE_STATUSES:
            return "status_not_evaluable"
        if cycle.window_end - cycle.window_start != self._interval:
            return "not_a_cycle_window"
        if self._anomaly.has_evaluations(cycle.id):
            return "already_evaluated"
        frontier = self._anomaly.latest_evaluated_window_end(cycle.source_key)
        if frontier is not None and cycle.window_start < frontier:
            return "window_out_of_order"
        return None

    def _evaluate_plant(
        self, plant: Plant, cycle: IngestionCycle, counts: dict[str, int]
    ) -> None:
        inverters = self._assets.list_inverters(plant.id)
        strings = sorted(
            (
                solar_string
                for inverter in inverters
                for solar_string in self._assets.list_strings(inverter.id)
            ),
            key=lambda solar_string: solar_string.id,
        )
        verdicts = self._verdicts(plant, cycle, inverters, strings)

        locked = {
            verdict.solar_string.id: self._lock_states(verdict) for verdict in verdicts
        }
        windows = self._cycles.window_starts(
            list(
                {
                    row.last_abnormal_cycle_id
                    for rows in locked.values()
                    for row in rows
                    if row.last_abnormal_cycle_id is not None
                }
            )
        )

        for verdict in verdicts:
            counts[verdict.kind] += 1
            rows = locked[verdict.solar_string.id]
            self._apply(verdict, rows, windows, cycle, counts)

    def _verdicts(
        self,
        plant: Plant,
        cycle: IngestionCycle,
        inverters: Sequence[Inverter],
        strings: Sequence[SolarString],
    ) -> list[_Verdict]:
        settings = self._settings
        window_start, window_end = cycle.window_start, cycle.window_end
        stale = timedelta(minutes=settings.stale_tolerance_minutes)
        env_tolerance = timedelta(
            minutes=settings.environment_match_tolerance_minutes
        )

        readings = {
            row.string_id: CycleReading(row.observed_at, row.current_a, row.quality)
            for row in self._telemetry.latest_per_string(
                [solar_string.id for solar_string in strings],
                start=window_start - stale,
                end=window_end,
            )
        }
        in_window = {
            string_id: reading
            for string_id, reading in readings.items()
            if window_start <= reading.observed_at < window_end
        }
        statuses = {
            inverter.id: {
                row.observed_at: row.status_norm
                for row in self._telemetry.inverter_readings_in_range(
                    inverter.id, window_start, window_end
                )
            }
            for inverter in inverters
        }
        sibling_currents: dict[uuid.UUID, dict[uuid.UUID, float]] = {}
        for solar_string in strings:
            reading = in_window.get(solar_string.id)
            if (
                solar_string.monitored
                and reading is not None
                and math.isfinite(reading.current_a)
                and reading.current_a >= 0
            ):
                sibling_currents.setdefault(solar_string.inverter_id, {})[
                    solar_string.id
                ] = reading.current_a

        lookup = BaselineLookup(self._application, plant.id, settings)
        irradiance_at: dict[datetime, float | None] = {}
        verdicts: list[_Verdict] = []
        for solar_string in strings:
            reading = in_window.get(solar_string.id)
            irradiance: float | None = None
            status: str | None = None
            baseline: ExpectedCurrent | InsufficientBaseline = InsufficientBaseline(
                solar_string.id, None
            )
            if reading is not None:
                if reading.observed_at not in irradiance_at:
                    environment = self._telemetry.environment_at(
                        plant.id, reading.observed_at, env_tolerance
                    )
                    irradiance_at[reading.observed_at] = (
                        None if environment is None else environment.irradiance_w_m2
                    )
                irradiance = irradiance_at[reading.observed_at]
                status = statuses[solar_string.inverter_id].get(reading.observed_at)
                baseline = lookup.expected(
                    solar_string.id, reading.observed_at, irradiance
                )
            verdict = eligibility(
                monitored=solar_string.monitored,
                window_start=window_start,
                window_end=window_end,
                reading=readings.get(solar_string.id),
                irradiance_w_m2=irradiance,
                inverter_status=status,
                baseline=baseline,
                stale_tolerance_minutes=settings.stale_tolerance_minutes,
                eval_min_irradiance_w_m2=settings.eval_min_irradiance_w_m2,
                zero_current_a=settings.zero_current_a,
            )
            result = None
            if isinstance(verdict, Eligible):
                siblings = [
                    current
                    for string_id, current in sibling_currents.get(
                        solar_string.inverter_id, {}
                    ).items()
                    if string_id != solar_string.id
                ]
                result = outcome(
                    verdict,
                    siblings,
                    zero_current_a=settings.zero_current_a,
                    zero_current_sibling_min_a=settings.zero_current_sibling_min_a,
                    low_current_ratio=settings.low_current_ratio,
                    high_current_ratio=settings.high_current_ratio,
                    low_current_high_severity_ratio=(
                        settings.low_current_high_severity_ratio
                    ),
                )
            verdicts.append(_Verdict(solar_string, verdict, result))
        return verdicts

    def _lock_states(self, verdict: _Verdict) -> list[AnomalyConfirmationState]:
        string_id = verdict.solar_string.id
        fingerprint = verdict.fingerprint
        rows = self._anomaly.other_open_states_for_update(string_id, fingerprint)
        if fingerprint is not None:
            rows.append(
                self._anomaly.get_or_create_state_for_update(string_id, fingerprint)
            )
        return rows

    def _apply(
        self,
        verdict: _Verdict,
        rows: Sequence[AnomalyConfirmationState],
        windows: dict[uuid.UUID, CycleWindow],
        cycle: IngestionCycle,
        counts: dict[str, int],
    ) -> None:
        transitions: list[dict[str, Any]] = []
        effects: list[tuple[str, Effect, StateSnapshot]] = []
        for row in rows:
            window = (
                None
                if row.last_abnormal_cycle_id is None
                else windows.get(row.last_abnormal_cycle_id)
            )
            before = StateSnapshot(
                state=row.state,
                consecutive_count=row.consecutive_count,
                first_abnormal_cycle_id=row.first_abnormal_cycle_id,
                last_abnormal_cycle_id=row.last_abnormal_cycle_id,
                last_abnormal_window_start=(
                    None if window is None else window.window_start
                ),
            )
            after, row_effects = transition(
                before,
                verdict.kind,
                verdict.fingerprint,
                row.fingerprint,
                cycle.id,
                cycle.window_start,
                self._interval,
            )
            row.state = after.state
            row.consecutive_count = after.consecutive_count
            row.first_abnormal_cycle_id = after.first_abnormal_cycle_id
            row.last_abnormal_cycle_id = after.last_abnormal_cycle_id
            row.last_evaluated_cycle_id = cycle.id
            if after != before:
                transitions.append(
                    {
                        "fingerprint": row.fingerprint,
                        "from_state": before.state,
                        "to_state": after.state,
                        "consecutive_count": after.consecutive_count,
                    }
                )
            effects.extend((row.fingerprint, effect, after) for effect in row_effects)

        self._anomaly.add_evaluation(_evaluation(verdict, cycle.id, transitions))
        recovered_now: set[str] = set()
        for fingerprint, effect, after in effects:
            if self._dispatch(
                verdict, fingerprint, effect, after, cycle.id, counts
            ):
                recovered_now.add(fingerprint)
        self._recover_alerts_already_cleared(verdict, recovered_now, counts)

    def _dispatch(
        self,
        verdict: _Verdict,
        fingerprint: str,
        effect: Effect,
        after: StateSnapshot,
        cycle_id: uuid.UUID,
        counts: dict[str, int],
    ) -> bool:
        string_id = verdict.solar_string.id
        if effect == "flagged":
            counts["flags"] += 1
            return False
        if effect == "reset":
            if verdict.kind == "normal":
                assert isinstance(verdict.eligibility, Eligible)
                active = self._alert_reads.get_active(string_id, fingerprint)
                if active is not None and active.recovered_at is None:
                    self._alerts.mark_recovered(
                        string_id,
                        fingerprint,
                        verdict.eligibility.reading.observed_at,
                    )
                    counts["recoveries"] += 1
                    return True
            return False
        assert isinstance(verdict.eligibility, Eligible)
        seen_at = verdict.eligibility.reading.observed_at
        if effect == "recovered":
            self._alerts.mark_recovered(string_id, fingerprint, seen_at)
            counts["recoveries"] += 1
            return True
        assert verdict.outcome is not None and verdict.outcome.severity is not None
        severity = verdict.outcome.severity
        if effect == "refreshed":
            counts["refreshes"] += 1
            if self._alert_reads.get_active(string_id, fingerprint) is not None:
                self._alerts.refresh(string_id, fingerprint, seen_at, severity)
                return False
        else:
            counts["confirmations"] += 1
        if not self._settings.alerts_enabled:
            return False
        assert after.first_abnormal_cycle_id is not None
        first = self._anomaly.get_evaluation(string_id, after.first_abnormal_cycle_id)
        assert first is not None and first.observed_at is not None
        self._dispatcher.publish(
            ConfirmedAlertEvent(
                string_id=string_id,
                fingerprint=fingerprint,
                severity=severity,
                cycle_id=cycle_id,
                first_detected_at=first.observed_at,
                confirmed_at=seen_at,
            )
        )
        return False

    def _recover_alerts_already_cleared(
        self,
        verdict: _Verdict,
        recovered_now: set[str],
        counts: dict[str, int],
    ) -> None:
        """Recover an open alert whose confirmation row is already none.

        An ineligible cycle can clear a restarted confirmation without proving
        the string is healthy. The next normal reading is what sets
        ``recovered_at``. Fingerprints recovered by a transition on this cycle
        are skipped so the same alert is not counted twice.
        """
        if verdict.kind != "normal":
            return
        assert isinstance(verdict.eligibility, Eligible)
        seen_at = verdict.eligibility.reading.observed_at
        string_id = verdict.solar_string.id
        for alert in self._alert_reads.list_active_unrecovered(string_id):
            if alert.fingerprint in recovered_now:
                continue
            state = self._anomaly.get_state(string_id, alert.fingerprint)
            if state is None or state.state != "none":
                continue
            self._alerts.mark_recovered(string_id, alert.fingerprint, seen_at)
            counts["recoveries"] += 1


def _evaluation(
    verdict: _Verdict, cycle_id: uuid.UUID, transitions: list[dict[str, Any]]
) -> AnomalyEvaluation:
    evaluation = AnomalyEvaluation(
        string_id=verdict.solar_string.id,
        cycle_id=cycle_id,
        outcome=verdict.kind,
        context_json={"transitions": transitions} if transitions else None,
    )
    result = verdict.eligibility
    if isinstance(result, Ineligible):
        evaluation.ineligibility_reason = result.reason
        evaluation.irradiance_w_m2 = result.irradiance_w_m2
        evaluation.baseline_level = result.baseline_level
        evaluation.baseline_confidence = result.baseline_confidence
        if result.reading is not None:
            evaluation.observed_at = result.reading.observed_at
            evaluation.actual_current_a = result.reading.current_a
        return evaluation
    assert verdict.outcome is not None
    evaluation.observed_at = result.reading.observed_at
    evaluation.actual_current_a = result.reading.current_a
    evaluation.irradiance_w_m2 = result.irradiance_w_m2
    evaluation.expected_current_a = result.expected.expected_current_a
    evaluation.baseline_level = result.expected.level
    evaluation.baseline_confidence = result.expected.confidence
    evaluation.deviation_ratio = verdict.outcome.deviation_ratio
    evaluation.fingerprint = verdict.outcome.fingerprint
    evaluation.severity = verdict.outcome.severity
    return evaluation
