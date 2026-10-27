import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime

from app.schemas.common import RequestSchema, ResponseSchema


class RunCycleRequest(RequestSchema):
    window_start: AwareDatetime


class CycleEvaluationSummary(ResponseSchema):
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


class RunCycleResponse(ResponseSchema):
    cycle_id: uuid.UUID
    status: str
    window_start: datetime
    window_end: datetime
    readings_received: int
    readings_stored: int
    readings_rejected: int
    error_summary: str | None
    evaluation: CycleEvaluationSummary | None = None


class RebuildBaselinesRequest(RequestSchema):
    window_days: int | None = None


class BaselineBuildReportResponse(ResponseSchema):
    plant_id: uuid.UUID
    version: int | None
    built_from_start: datetime | None
    built_from_end: datetime | None
    samples_used: int
    cells_written: int
    strings_with_string_cells: int
    strings_insufficient: list[str]
    strings_without_samples: list[str] = []


class RebuildBaselinesResponse(ResponseSchema):
    reports: list[BaselineBuildReportResponse]


class SyncAssetsResponse(ResponseSchema):
    created: int
    updated: int
    unchanged: int


class SourceHealthResponse(ResponseSchema):
    ok: bool
    source_time: datetime | None


class ConfirmAssetMappingRequest(RequestSchema):
    asset_type: Literal["plant", "inverter", "string"]
    asset_id: uuid.UUID
    source_key: str
    source_asset_id: str


class AssetMappingResponse(ResponseSchema):
    id: uuid.UUID
    asset_type: Literal["plant", "inverter", "string"]
    asset_id: uuid.UUID
    source_key: str
    source_asset_id: str
    confirmed_at: datetime


class AssetMappingProposalResponse(ResponseSchema):
    asset_type: Literal["plant", "inverter", "string"]
    asset_id: uuid.UUID
    source_key: str
    source_asset_id: str
    code: str


class AssetMappingsResponse(ResponseSchema):
    confirmed: list[AssetMappingResponse]
    proposed: list[AssetMappingProposalResponse]


class DemoScenarioResponse(ResponseSchema):
    plant_id: uuid.UUID
    flag_string_id: uuid.UUID
    alert_id: uuid.UUID
    toggle_string_id: uuid.UUID
