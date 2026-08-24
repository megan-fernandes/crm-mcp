from week_4_5_mcp.errors import NonTransientConnectorError, TransientConnectorError

TRANSIENT_STATUSES = {429, 500, 502, 503, 504}
NON_RETRYABLE_STATUSES = {400, 401, 403, 404, 409, 422}

_queues: dict[str, list[int]] = {}


def queue_failures(source: str, status_codes: list[int]) -> None:
    """Dev-only: force the next len(status_codes) calls against `source` to fail with these codes, in order."""
    _queues.setdefault(source, []).extend(status_codes)


def reset(source: str | None = None) -> None:
    if source is None:
        _queues.clear()
    else:
        _queues.pop(source, None)


def maybe_raise(source: str) -> None:
    queue = _queues.get(source)
    if not queue:
        return
    status_code = queue.pop(0)
    if status_code in TRANSIENT_STATUSES:
        raise TransientConnectorError(source, status_code)
    raise NonTransientConnectorError(source, status_code)
