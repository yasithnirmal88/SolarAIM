import threading

from app.core.config import Settings
from app.sources.base import ExternalSourceClient
from app.sources.fake import FakeSourceClient
from app.sources.mock import MockSourceClient
from app.sources.northbound import NorthboundClient

# One Northbound client per process. A second login invalidates the token
# the process is already using.
_northbound_lock = threading.Lock()
_cached_northbound: NorthboundClient | None = None
_cached_northbound_key: tuple[str, str, str, float] | None = None


def is_shared_source_client(source: ExternalSourceClient) -> bool:
    """True when ``source`` is the process-wide Northbound client."""
    with _northbound_lock:
        return source is _cached_northbound


def get_source_client(settings: Settings) -> ExternalSourceClient:
    if settings.source_adapter == "fake":
        return FakeSourceClient()
    if settings.source_adapter == "mock":
        return MockSourceClient(
            settings.source_base_url,
            timeout_seconds=settings.source_timeout_seconds,
        )
    return _shared_northbound(settings)


def _northbound_key(settings: Settings) -> tuple[str, str, str, float]:
    return (
        settings.northbound_base_url.strip(),
        settings.northbound_user_name.get_secret_value(),
        settings.northbound_system_code.get_secret_value(),
        settings.source_timeout_seconds,
    )


def _shared_northbound(settings: Settings) -> NorthboundClient:
    global _cached_northbound, _cached_northbound_key
    key = _northbound_key(settings)
    with _northbound_lock:
        if _cached_northbound is not None and _cached_northbound_key == key:
            return _cached_northbound
        client = NorthboundClient(settings)
        previous = _cached_northbound
        _cached_northbound = client
        _cached_northbound_key = key
    if previous is not None:
        previous.close()
    return client
