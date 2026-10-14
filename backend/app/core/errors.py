"""Domain failures. Phase 6 maps these to HTTP responses."""


class DomainError(Exception):
    """A business rule rejected the operation."""


class NotFoundError(DomainError):
    """The record does not exist."""


class InvalidTransitionError(DomainError):
    """The status change is not allowed."""


class ValidationError(DomainError):
    """The supplied values are not acceptable."""
