import uuid
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import NamedTuple

from sqlalchemy import (
    Date,
    DateTime,
    Exists,
    Uuid,
    cast,
    column,
    exists,
    func,
    or_,
    select,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, distinct_on
from sqlalchemy.exc import IntegrityError

from app.models.telemetry.readings import (
    EnvironmentReading,
    InverterReading,
    PlantReading,
    StringReading,
)
from app.repositories.base import Repository, RepositoryError

# A later cycle replaying the same measurements is already present.
# ingestion_cycle_id and reading_id are not compared.
_STRING_VALUES = ("current_a", "voltage_v", "quality", "source_record_id")
_INVERTER_VALUES = (
    "active_power_kw",
    "status_text",
    "status_norm",
    "daily_energy_kwh",
    "internal_temp_c",
)
_ENVIRONMENT_VALUES = (
    "irradiance_w_m2",
    "ambient_temp_c",
    "module_temp_c",
    "wind_speed_ms",
)
_PLANT_VALUES = ("active_power_kw", "daily_yield_kwh", "total_yield_kwh")


class InsertOutcome(StrEnum):
    INSERTED = "inserted"
    ALREADY_PRESENT = "already_present"
    CONFLICT = "conflict"


class BaselineSample(NamedTuple):
    string_id: uuid.UUID
    observed_at: datetime
    current_a: float
    irradiance_w_m2: float


def _match(
    existing: object, incoming: object, fields: tuple[str, ...]
) -> InsertOutcome:
    for name in fields:
        if getattr(existing, name) != getattr(incoming, name):
            return InsertOutcome.CONFLICT
    return InsertOutcome.ALREADY_PRESENT


class TelemetryRepository(Repository):
    def insert_string_reading(self, reading: StringReading) -> InsertOutcome:
        existing = self._string_by_identity(reading)
        if existing is not None:
            return _match(existing, reading, _STRING_VALUES)
        if self._string_by_source_record(reading) is not None:
            return InsertOutcome.CONFLICT
        return self._persist_new(reading, lambda: self._recover_string(reading))

    def insert_inverter_reading(self, reading: InverterReading) -> InsertOutcome:
        existing = self._inverter_by_identity(reading)
        if existing is not None:
            return _match(existing, reading, _INVERTER_VALUES)
        return self._persist_new(reading, lambda: self._recover_inverter(reading))

    def insert_environment_reading(
        self, reading: EnvironmentReading
    ) -> InsertOutcome:
        existing = self._environment_by_identity(reading)
        if existing is not None:
            return _match(existing, reading, _ENVIRONMENT_VALUES)
        return self._persist_new(
            reading, lambda: self._recover_environment(reading)
        )

    def insert_plant_reading(self, reading: PlantReading) -> InsertOutcome:
        existing = self._plant_by_identity(reading)
        if existing is not None:
            return _match(existing, reading, _PLANT_VALUES)
        return self._persist_new(reading, lambda: self._recover_plant(reading))

    def latest_per_string(
        self,
        string_ids: Sequence[uuid.UUID],
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[StringReading]:
        if not string_ids:
            return []
        statement = select(StringReading).where(
            StringReading.string_id.in_(tuple(string_ids))
        )
        if start is not None:
            statement = statement.where(StringReading.observed_at >= start)
        if end is not None:
            statement = statement.where(StringReading.observed_at < end)
        statement = statement.ext(distinct_on(StringReading.string_id)).order_by(
            StringReading.string_id,
            StringReading.observed_at.desc(),
            StringReading.reading_id.desc(),
        )
        return list(self._session.scalars(statement).all())

    def latest_plant_reading(self, plant_id: uuid.UUID) -> PlantReading | None:
        return self._session.scalar(
            select(PlantReading)
            .where(PlantReading.plant_id == plant_id)
            .order_by(PlantReading.observed_at.desc(), PlantReading.source_key)
            .limit(1)
        )

    def plant_readings_in_range(
        self, plant_id: uuid.UUID, start: datetime, end: datetime
    ) -> list[PlantReading]:
        statement = (
            select(PlantReading)
            .where(
                PlantReading.plant_id == plant_id,
                PlantReading.observed_at >= start,
                PlantReading.observed_at < end,
            )
            .order_by(PlantReading.observed_at, PlantReading.source_key)
        )
        return list(self._session.scalars(statement).all())

    def daily_yield_in_range(
        self, plant_id: uuid.UUID, start: datetime, end: datetime, timezone: str
    ) -> list[tuple[date, float]]:
        """Largest ``daily_yield_kwh`` per plant-local calendar day in ``[start, end)``.

        ``daily_yield_kwh`` is cumulative for the local day and resets at local
        midnight, so the largest value of a day is that day's yield so far.
        """
        local_day = cast(func.timezone(timezone, PlantReading.observed_at), Date)
        statement = (
            select(local_day, func.max(PlantReading.daily_yield_kwh))
            .where(
                PlantReading.plant_id == plant_id,
                PlantReading.observed_at >= start,
                PlantReading.observed_at < end,
                PlantReading.daily_yield_kwh.is_not(None),
            )
            .group_by(local_day)
            .order_by(local_day)
        )
        return [(day, float(total)) for day, total in self._session.execute(statement)]

    def latest_string_observed_at(
        self, string_ids: Sequence[uuid.UUID]
    ) -> datetime | None:
        if not string_ids:
            return None
        return self._session.scalar(
            select(func.max(StringReading.observed_at)).where(
                StringReading.string_id.in_(tuple(string_ids))
            )
        )

    def string_readings_in_range(
        self, string_id: uuid.UUID, start: datetime, end: datetime
    ) -> list[StringReading]:
        statement = (
            select(StringReading)
            .where(
                StringReading.string_id == string_id,
                StringReading.observed_at >= start,
                StringReading.observed_at < end,
            )
            .order_by(StringReading.observed_at, StringReading.reading_id)
        )
        return list(self._session.scalars(statement).all())

    def string_readings_for_strings_in_range(
        self, string_ids: Sequence[uuid.UUID], start: datetime, end: datetime
    ) -> list[StringReading]:
        """Readings of several strings in ``[start, end)``, by string then time."""
        if not string_ids:
            return []
        statement = (
            select(StringReading)
            .where(
                StringReading.string_id.in_(tuple(string_ids)),
                StringReading.observed_at >= start,
                StringReading.observed_at < end,
            )
            .order_by(
                StringReading.string_id,
                StringReading.observed_at,
                StringReading.reading_id,
            )
        )
        return list(self._session.scalars(statement).all())

    def inverter_readings_in_range(
        self, inverter_id: uuid.UUID, start: datetime, end: datetime
    ) -> list[InverterReading]:
        statement = (
            select(InverterReading)
            .where(
                InverterReading.inverter_id == inverter_id,
                InverterReading.observed_at >= start,
                InverterReading.observed_at < end,
            )
            .order_by(InverterReading.observed_at)
        )
        return list(self._session.scalars(statement).all())

    def environment_readings_in_range(
        self, plant_id: uuid.UUID, start: datetime, end: datetime
    ) -> list[EnvironmentReading]:
        statement = (
            select(EnvironmentReading)
            .where(
                EnvironmentReading.plant_id == plant_id,
                EnvironmentReading.observed_at >= start,
                EnvironmentReading.observed_at < end,
            )
            .order_by(EnvironmentReading.observed_at)
        )
        return list(self._session.scalars(statement).all())

    def environment_at(
        self,
        plant_id: uuid.UUID,
        observed_at: datetime,
        tolerance: timedelta,
    ) -> EnvironmentReading | None:
        distance = func.abs(
            func.extract("epoch", EnvironmentReading.observed_at)
            - func.extract("epoch", observed_at)
        )
        statement = (
            select(EnvironmentReading)
            .where(
                EnvironmentReading.plant_id == plant_id,
                EnvironmentReading.observed_at >= observed_at - tolerance,
                EnvironmentReading.observed_at <= observed_at + tolerance,
            )
            .order_by(
                distance,
                EnvironmentReading.observed_at,
                EnvironmentReading.source_key,
            )
            .limit(1)
        )
        return self._session.scalar(statement)

    def baseline_samples(
        self,
        string_inverters: Sequence[tuple[uuid.UUID, uuid.UUID]],
        *,
        plant_id: uuid.UUID,
        start: datetime,
        end: datetime,
        min_irradiance: float,
        env_tolerance: timedelta,
        inverter_status: str,
        exclusions: Sequence[tuple[uuid.UUID, datetime, datetime | None]] = (),
    ) -> list[BaselineSample]:
        """String readings in ``[start, end]`` that may feed a baseline.

        Strings and exclusion intervals come from the application store, so
        they arrive as arrays rather than through a cross-database join.
        """
        if not string_inverters:
            return []
        pairs = (
            func.unnest(
                cast([pair[0] for pair in string_inverters], ARRAY(Uuid)),
                cast([pair[1] for pair in string_inverters], ARRAY(Uuid)),
            )
            .table_valued(column("string_id", Uuid), column("inverter_id", Uuid))
            .render_derived(name="pairs")
        )
        distance = func.abs(
            func.extract("epoch", EnvironmentReading.observed_at)
            - func.extract("epoch", StringReading.observed_at)
        )
        environment = (
            select(EnvironmentReading.irradiance_w_m2)
            .where(
                EnvironmentReading.plant_id == plant_id,
                EnvironmentReading.irradiance_w_m2.is_not(None),
                EnvironmentReading.observed_at
                >= StringReading.observed_at - env_tolerance,
                EnvironmentReading.observed_at
                <= StringReading.observed_at + env_tolerance,
            )
            .order_by(
                distance,
                EnvironmentReading.observed_at,
                EnvironmentReading.source_key,
            )
            .limit(1)
            .lateral("environment")
        )
        inverter_in_status = exists().where(
            InverterReading.inverter_id == pairs.c.inverter_id,
            InverterReading.observed_at == StringReading.observed_at,
            InverterReading.status_norm == inverter_status,
        )
        statement = (
            select(
                StringReading.string_id,
                StringReading.observed_at,
                StringReading.current_a,
                environment.c.irradiance_w_m2,
            )
            .join_from(
                StringReading, pairs, pairs.c.string_id == StringReading.string_id
            )
            .join(environment, true())
            .where(
                StringReading.observed_at >= start,
                StringReading.observed_at <= end,
                environment.c.irradiance_w_m2 >= min_irradiance,
                inverter_in_status,
            )
            .order_by(StringReading.string_id, StringReading.observed_at)
        )
        if exclusions:
            statement = statement.where(~self._excluded(exclusions))
        return [BaselineSample(*row) for row in self._session.execute(statement)]

    @staticmethod
    def _excluded(
        exclusions: Sequence[tuple[uuid.UUID, datetime, datetime | None]],
    ) -> Exists:
        moment = DateTime(timezone=True)
        intervals = (
            func.unnest(
                cast([row[0] for row in exclusions], ARRAY(Uuid)),
                cast([row[1] for row in exclusions], ARRAY(moment)),
                cast([row[2] for row in exclusions], ARRAY(moment)),
            )
            .table_valued(
                column("string_id", Uuid),
                column("excluded_from", moment),
                column("excluded_until", moment),
            )
            .render_derived(name="excluded")
        )
        return (
            exists()
            .select_from(intervals)
            .where(
                intervals.c.string_id == StringReading.string_id,
                intervals.c.excluded_from <= StringReading.observed_at,
                or_(
                    intervals.c.excluded_until.is_(None),
                    StringReading.observed_at < intervals.c.excluded_until,
                ),
            )
        )

    def _persist_new(
        self,
        reading: object,
        recover: Callable[[], InsertOutcome | None],
    ) -> InsertOutcome:
        try:
            with self._session.begin_nested():
                self._session.add(reading)
                self._session.flush()
        except IntegrityError as exc:
            if reading in self._session:
                self._session.expunge(reading)
            outcome = recover()
            if outcome is not None:
                return outcome
            raise RepositoryError("record conflicts with an existing row") from exc
        return InsertOutcome.INSERTED

    def _recover_string(self, reading: StringReading) -> InsertOutcome | None:
        existing = self._string_by_identity(reading)
        if existing is not None:
            return _match(existing, reading, _STRING_VALUES)
        if self._string_by_source_record(reading) is not None:
            return InsertOutcome.CONFLICT
        return None

    def _recover_inverter(self, reading: InverterReading) -> InsertOutcome | None:
        existing = self._inverter_by_identity(reading)
        if existing is None:
            return None
        return _match(existing, reading, _INVERTER_VALUES)

    def _recover_environment(
        self, reading: EnvironmentReading
    ) -> InsertOutcome | None:
        existing = self._environment_by_identity(reading)
        if existing is None:
            return None
        return _match(existing, reading, _ENVIRONMENT_VALUES)

    def _recover_plant(self, reading: PlantReading) -> InsertOutcome | None:
        existing = self._plant_by_identity(reading)
        if existing is None:
            return None
        return _match(existing, reading, _PLANT_VALUES)

    def _string_by_identity(self, reading: StringReading) -> StringReading | None:
        return self._session.scalar(
            select(StringReading).where(
                StringReading.observed_at == reading.observed_at,
                StringReading.source_key == reading.source_key,
                StringReading.string_id == reading.string_id,
            )
        )

    def _string_by_source_record(
        self, reading: StringReading
    ) -> StringReading | None:
        if reading.source_record_id is None:
            return None
        return self._session.scalar(
            select(StringReading).where(
                StringReading.observed_at == reading.observed_at,
                StringReading.source_key == reading.source_key,
                StringReading.source_record_id == reading.source_record_id,
            )
        )

    def _inverter_by_identity(
        self, reading: InverterReading
    ) -> InverterReading | None:
        return self._session.scalar(
            select(InverterReading).where(
                InverterReading.observed_at == reading.observed_at,
                InverterReading.source_key == reading.source_key,
                InverterReading.inverter_id == reading.inverter_id,
            )
        )

    def _environment_by_identity(
        self, reading: EnvironmentReading
    ) -> EnvironmentReading | None:
        return self._session.scalar(
            select(EnvironmentReading).where(
                EnvironmentReading.observed_at == reading.observed_at,
                EnvironmentReading.source_key == reading.source_key,
                EnvironmentReading.plant_id == reading.plant_id,
            )
        )

    def _plant_by_identity(self, reading: PlantReading) -> PlantReading | None:
        return self._session.scalar(
            select(PlantReading).where(
                PlantReading.observed_at == reading.observed_at,
                PlantReading.source_key == reading.source_key,
                PlantReading.plant_id == reading.plant_id,
            )
        )
