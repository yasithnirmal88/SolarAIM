"""Pydantic API schemas: example payloads and request validation rules."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.alerts import (
    AlertDetailResponse,
    AlertResolveRequest,
    AlertResponse,
)
from app.schemas.assets import (
    InverterResponse,
    LastCycleSummary,
    PlantDetailResponse,
    PlantResponse,
    StringMonitoredPatch,
    StringResponse,
)
from app.schemas.auth import LoginRequest, MeResponse, TokenResponse
from app.schemas.baselines import BaselineCellResponse
from app.schemas.common import ErrorBody, ErrorEnvelope, Page
from app.schemas.configuration import (
    ConfigurationCategoryResponse,
    ConfigurationItem,
    ConfigurationUpdateRequest,
)
from app.schemas.cycles import (
    EvaluationCounts,
    IngestionCycleDetailResponse,
    IngestionCycleResponse,
)
from app.schemas.evaluations import EvaluationResponse
from app.schemas.flags import FlagResponse
from app.schemas.maintenance import (
    MaintenanceCompleteRequest,
    MaintenanceCreateRequest,
    MaintenanceTaskResponse,
)
from app.schemas.operations import (
    BaselineBuildReportResponse,
    CycleEvaluationSummary,
    RebuildBaselinesRequest,
    RebuildBaselinesResponse,
    RunCycleRequest,
    RunCycleResponse,
    SourceHealthResponse,
    SyncAssetsResponse,
)
from app.schemas.readings import (
    EnvironmentReadingPoint,
    LatestStringReading,
    PlantReadingResponse,
    StringReadingPoint,
)
from app.schemas.time import TimeRangeQuery

_TS = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
_ID = uuid.UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
_STRING_ID = uuid.UUID("11111111-2222-3333-4444-555555555555")


SCHEMA_EXAMPLES: list[tuple[type, dict[str, Any]]] = [
    (ErrorBody, {"code": "not_found", "message": "not found"}),
    (
        ErrorEnvelope,
        {"error": {"code": "validation_error", "message": "validation error"}},
    ),
    (Page[PlantResponse], {"items": [], "total": 0, "limit": 50, "offset": 0}),
    (LoginRequest, {"username": "master", "password": "secret"}),
    (
        TokenResponse,
        {
            "access_token": "jwt",
            "token_type": "bearer",
            "expires_at": _TS,
        },
    ),
    (
        MeResponse,
        {
            "id": _ID,
            "username": "master",
            "email": "ops@example.com",
            "active": True,
        },
    ),
    (
        TimeRangeQuery,
        {"from": _TS, "to": datetime(2026, 1, 16, 12, 0, tzinfo=UTC)},
    ),
    (
        PlantResponse,
        {
            "id": _ID,
            "code": "mdb1",
            "name": "MDB Plant",
            "timezone": "Asia/Colombo",
            "active": True,
            "source_key": "fake",
        },
    ),
    (
        LastCycleSummary,
        {
            "id": _ID,
            "status": "succeeded",
            "window_start": _TS,
            "window_end": datetime(2026, 1, 15, 12, 10, tzinfo=UTC),
        },
    ),
    (
        PlantDetailResponse,
        {
            "id": _ID,
            "code": "mdb1",
            "name": "MDB Plant",
            "timezone": "Asia/Colombo",
            "active": True,
            "source_key": "fake",
            "string_count": 32,
            "monitored_count": 30,
            "open_alert_count": 2,
            "last_cycle": None,
        },
    ),
    (
        InverterResponse,
        {
            "id": _ID,
            "plant_id": _STRING_ID,
            "code": "inv-01",
            "name": "Inverter 1",
            "logger_code": "SL-01",
            "active": True,
        },
    ),
    (
        StringResponse,
        {
            "id": _STRING_ID,
            "inverter_id": _ID,
            "code": "pv01",
            "name": "String 1",
            "input_index": 1,
            "mppt_group": 1,
            "monitored": True,
            "active": True,
        },
    ),
    (StringMonitoredPatch, {"monitored": False}),
    (
        StringReadingPoint,
        {
            "observed_at": _TS,
            "current_a": 8.5,
            "voltage_v": 600.0,
            "quality": "ok",
            "expected_current_a": 8.0,
            "deviation_ratio": 1.06,
        },
    ),
    (
        EnvironmentReadingPoint,
        {
            "observed_at": _TS,
            "irradiance_w_m2": 850.0,
            "ambient_temp_c": 32.0,
            "module_temp_c": 45.0,
            "wind_speed_ms": 2.5,
        },
    ),
    (
        LatestStringReading,
        {
            "string_id": _STRING_ID,
            "observed_at": _TS,
            "current_a": 7.2,
            "voltage_v": None,
            "quality": "ok",
        },
    ),
    (
        IngestionCycleResponse,
        {
            "id": _ID,
            "source_key": "fake",
            "window_start": _TS,
            "window_end": datetime(2026, 1, 15, 12, 10, tzinfo=UTC),
            "started_at": _TS,
            "finished_at": datetime(2026, 1, 15, 12, 5, tzinfo=UTC),
            "status": "succeeded",
            "readings_received": 100,
            "readings_stored": 98,
            "readings_rejected": 2,
            "error_summary": None,
        },
    ),
    (
        EvaluationCounts,
        {"normal": 30, "abnormal": 1, "ineligible": 1},
    ),
    (
        IngestionCycleDetailResponse,
        {
            "id": _ID,
            "source_key": "fake",
            "window_start": _TS,
            "window_end": datetime(2026, 1, 15, 12, 10, tzinfo=UTC),
            "started_at": _TS,
            "finished_at": None,
            "status": "partial",
            "readings_received": 10,
            "readings_stored": 9,
            "readings_rejected": 1,
            "error_summary": "one reject",
            "evaluation_counts": {"normal": 8, "abnormal": 0, "ineligible": 1},
        },
    ),
    (
        FlagResponse,
        {
            "string_id": _STRING_ID,
            "fingerprint": "low_current",
            "consecutive_count": 1,
            "last_abnormal_cycle_id": _ID,
            "window_start": _TS,
            "window_end": datetime(2026, 1, 15, 12, 10, tzinfo=UTC),
        },
    ),
    (
        PlantReadingResponse,
        {
            "observed_at": _TS,
            "active_power_kw": 83.9,
            "daily_yield_kwh": 197.3,
            "total_yield_kwh": 51234.6,
        },
    ),
    (
        EvaluationResponse,
        {
            "id": _ID,
            "string_id": _STRING_ID,
            "cycle_id": _ID,
            "observed_at": _TS,
            "actual_current_a": 1.0,
            "expected_current_a": 8.0,
            "deviation_ratio": 0.125,
            "irradiance_w_m2": 500.0,
            "baseline_level": "string",
            "baseline_confidence": "high",
            "outcome": "abnormal",
            "fingerprint": "low_current",
            "ineligibility_reason": None,
            "severity": "high",
            "evaluated_at": _TS,
            "context_json": None,
        },
    ),
    (
        BaselineCellResponse,
        {
            "string_id": _STRING_ID,
            "irradiance_bucket": 800,
            "hour_of_day_local": 11,
            "month": 1,
            "version": 3,
            "expected_current_a": 8.1,
            "p10_current_a": 7.0,
            "p90_current_a": 9.2,
            "sample_count": 24,
        },
    ),
    (
        AlertResponse,
        {
            "id": _ID,
            "string_id": _STRING_ID,
            "fingerprint": "low_current",
            "status": "open",
            "severity": "high",
            "first_detected_at": _TS,
            "confirmed_at": _TS,
            "last_seen_at": _TS,
            "recovered_at": None,
            "acknowledged_by": None,
            "acknowledged_at": None,
            "resolved_by": None,
            "resolved_at": None,
            "resolution_note": None,
        },
    ),
    (
        AlertDetailResponse,
        {
            "id": _ID,
            "string_id": _STRING_ID,
            "fingerprint": "low_current",
            "status": "acknowledged",
            "severity": "medium",
            "first_detected_at": _TS,
            "confirmed_at": _TS,
            "last_seen_at": _TS,
            "recovered_at": None,
            "acknowledged_by": _ID,
            "acknowledged_at": _TS,
            "resolved_by": None,
            "resolved_at": None,
            "resolution_note": None,
            "timeline": [],
        },
    ),
    (AlertResolveRequest, {"note": "replaced fuse"}),
    (
        MaintenanceTaskResponse,
        {
            "id": _ID,
            "asset_type": "string",
            "asset_id": _STRING_ID,
            "alert_id": _ID,
            "title": "Inspect string",
            "description": None,
            "assignee": "crew-a",
            "status": "open",
            "created_at": _TS,
            "updated_at": _TS,
            "completion_note": None,
        },
    ),
    (
        MaintenanceCreateRequest,
        {
            "alert_id": _ID,
            "title": "Follow-up",
            "description": "Check terminals",
        },
    ),
    (MaintenanceCompleteRequest, {"note": "done"}),
    (
        ConfigurationCategoryResponse,
        {
            "category": "detection",
            "items": [{"key": "low_current_ratio", "value": 0.6}],
        },
    ),
    (ConfigurationItem, {"key": "cycle_interval_minutes", "value": 10}),
    (ConfigurationUpdateRequest, {"value": 0.55}),
    (RunCycleRequest, {"window_start": _TS}),
    (
        CycleEvaluationSummary,
        {
            "cycle_id": _ID,
            "status": "evaluated",
            "skip_reason": None,
            "normal": 28,
            "abnormal": 2,
            "ineligible": 2,
        },
    ),
    (
        RunCycleResponse,
        {
            "cycle_id": _ID,
            "status": "succeeded",
            "window_start": _TS,
            "window_end": datetime(2026, 1, 15, 12, 10, tzinfo=UTC),
            "readings_received": 50,
            "readings_stored": 50,
            "readings_rejected": 0,
            "error_summary": None,
            "evaluation": None,
        },
    ),
    (RebuildBaselinesRequest, {"window_days": 60}),
    (
        BaselineBuildReportResponse,
        {
            "plant_id": _ID,
            "version": 4,
            "built_from_start": _TS,
            "built_from_end": datetime(2026, 1, 14, 0, 0, tzinfo=UTC),
            "samples_used": 12000,
            "cells_written": 800,
            "strings_with_string_cells": 30,
            "strings_insufficient": ["pv05"],
        },
    ),
    (
        RebuildBaselinesResponse,
        {
            "reports": [
                {
                    "plant_id": _ID,
                    "version": 4,
                    "built_from_start": _TS,
                    "built_from_end": _TS,
                    "samples_used": 1,
                    "cells_written": 1,
                    "strings_with_string_cells": 1,
                    "strings_insufficient": [],
                }
            ]
        },
    ),
    (SyncAssetsResponse, {"created": 1, "updated": 2, "unchanged": 10}),
    (SourceHealthResponse, {"ok": True, "source_time": _TS}),
]


@pytest.mark.parametrize(("schema_cls", "payload"), SCHEMA_EXAMPLES)
def test_schema_example_validates(schema_cls: type, payload: dict[str, Any]) -> None:
    schema_cls.model_validate(payload)


def test_request_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError) as exc_info:
        LoginRequest.model_validate(
            {"username": "master", "password": "x", "extra": True}
        )
    assert "extra" in str(exc_info.value).lower()


def test_time_range_rejects_naive_datetime() -> None:
    naive = datetime(2026, 1, 15, 12, 0)
    with pytest.raises(ValidationError):
        TimeRangeQuery.model_validate(
            {"from": naive, "to": datetime(2026, 1, 16, 12, 0, tzinfo=UTC)}
        )


def test_maintenance_create_rejects_both_targets() -> None:
    with pytest.raises(ValidationError):
        MaintenanceCreateRequest.model_validate(
            {
                "alert_id": _ID,
                "asset_type": "string",
                "asset_id": _STRING_ID,
                "title": "x",
            }
        )
