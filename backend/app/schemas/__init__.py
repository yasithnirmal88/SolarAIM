"""Pydantic request and response models for the versioned REST API."""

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
from app.schemas.common import ErrorBody, ErrorEnvelope, Page, RequestSchema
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
    AssetMappingProposalResponse,
    AssetMappingResponse,
    AssetMappingsResponse,
    BaselineBuildReportResponse,
    ConfirmAssetMappingRequest,
    CycleEvaluationSummary,
    DemoScenarioResponse,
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
    PlantReadingHistoryPoint,
    PlantReadingResponse,
    StringReadingPoint,
)
from app.schemas.time import TimeRangeQuery

__all__ = [
    "AlertDetailResponse",
    "AlertResolveRequest",
    "AlertResponse",
    "AssetMappingProposalResponse",
    "AssetMappingResponse",
    "AssetMappingsResponse",
    "BaselineBuildReportResponse",
    "ConfirmAssetMappingRequest",
    "BaselineCellResponse",
    "ConfigurationCategoryResponse",
    "ConfigurationItem",
    "ConfigurationUpdateRequest",
    "CycleEvaluationSummary",
    "DemoScenarioResponse",
    "ErrorBody",
    "ErrorEnvelope",
    "EvaluationCounts",
    "EvaluationResponse",
    "EnvironmentReadingPoint",
    "FlagResponse",
    "IngestionCycleDetailResponse",
    "IngestionCycleResponse",
    "InverterResponse",
    "LastCycleSummary",
    "LatestStringReading",
    "LoginRequest",
    "MaintenanceCompleteRequest",
    "MaintenanceCreateRequest",
    "MaintenanceTaskResponse",
    "MeResponse",
    "Page",
    "PlantDetailResponse",
    "PlantReadingHistoryPoint",
    "PlantReadingResponse",
    "PlantResponse",
    "RebuildBaselinesRequest",
    "RebuildBaselinesResponse",
    "RequestSchema",
    "RunCycleRequest",
    "RunCycleResponse",
    "SourceHealthResponse",
    "StringMonitoredPatch",
    "StringReadingPoint",
    "StringResponse",
    "SyncAssetsResponse",
    "TimeRangeQuery",
    "TokenResponse",
]
