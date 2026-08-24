class DomainError(Exception):
    """Base class for all structured domain errors surfaced to MCP callers."""


class ConnectorNotFoundError(DomainError):
    pass


class CapabilityNotSupportedError(DomainError):
    pass


class RateLimitExceededError(DomainError):
    def __init__(self, source: str, reset_at: str) -> None:
        self.source = source
        self.reset_at = reset_at
        super().__init__(f"Rate limit exceeded for {source!r}; resets at {reset_at}")


class TransientConnectorError(DomainError):
    def __init__(self, source: str, status_code: int) -> None:
        self.source = source
        self.status_code = status_code
        super().__init__(f"Transient error from {source!r} connector (status {status_code})")


class NonTransientConnectorError(DomainError):
    def __init__(self, source: str, status_code: int) -> None:
        self.source = source
        self.status_code = status_code
        super().__init__(f"Non-transient error from {source!r} connector (status {status_code})")


class InvalidCursorError(DomainError):
    pass


class IdempotencyConflictError(DomainError):
    pass


class OperationNotFoundError(DomainError):
    pass


class OperationExpiredError(DomainError):
    pass


class ConfirmationRequiredError(DomainError):
    pass


class InvalidConfirmationError(DomainError):
    pass


class BlastRadiusExceededError(DomainError):
    def __init__(self, records_affected: int, limit: int) -> None:
        self.records_affected = records_affected
        self.limit = limit
        super().__init__(f"Blast radius exceeded: {records_affected} records affected (limit {limit})")


class ConcurrentModificationError(DomainError):
    pass


class NonReversibleOperationError(DomainError):
    pass
