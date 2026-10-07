from collections.abc import Iterator
from datetime import datetime
from typing import Protocol

from app.sources.dto import SourceAsset, SourceBatch, SourceHealth


class SourceUnavailableError(Exception):
    """The source could not be reached or failed transiently. Retryable."""


class SourceContractError(Exception):
    """The source answered with data that breaks the contract. Not retryable."""


class ExternalSourceClient(Protocol):
    source_key: str

    def fetch_assets(self) -> list[SourceAsset]: ...

    def fetch_readings(
        self, window_start: datetime, window_end: datetime
    ) -> SourceBatch: ...

    def fetch_history(
        self, start: datetime, end: datetime
    ) -> Iterator[SourceBatch]: ...

    def health(self) -> SourceHealth: ...
