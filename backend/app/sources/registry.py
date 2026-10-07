from app.core.config import Settings
from app.sources.base import ExternalSourceClient
from app.sources.fake import FakeSourceClient
from app.sources.mock import MockSourceClient


def get_source_client(settings: Settings) -> ExternalSourceClient:
    if settings.source_adapter == "fake":
        return FakeSourceClient()
    if settings.source_adapter == "mock":
        return MockSourceClient(
            settings.source_base_url,
            timeout_seconds=settings.source_timeout_seconds,
        )
    raise NotImplementedError(
        "SOURCE_ADAPTER=northbound is not implemented until Phase 8"
    )
