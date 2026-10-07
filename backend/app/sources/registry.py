from app.core.config import Settings
from app.sources.base import ExternalSourceClient
from app.sources.fake import FakeSourceClient


def get_source_client(settings: Settings) -> ExternalSourceClient:
    if settings.source_adapter == "fake":
        return FakeSourceClient()
    if settings.source_adapter == "northbound":
        raise NotImplementedError(
            "SOURCE_ADAPTER=northbound is not implemented until Phase 8"
        )
    raise NotImplementedError("SOURCE_ADAPTER=mock is not implemented yet")
