from collections.abc import Awaitable, Callable
from typing import TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.errors import NonTransientConnectorError, TransientConnectorError
from week_4_5_mcp.services.rate_limit import RateLimitManager
from week_4_5_mcp.services.retry import with_retry

T = TypeVar("T")

_rate_limiter = RateLimitManager()


async def call_connector(session: AsyncSession, source: str, fn: Callable[[], Awaitable[T]]) -> T:
    """The full reliability pipeline for one connector call: rate-limit check -> retry transient
    failures with backoff -> record connector health. Non-transient failures propagate immediately."""
    await _rate_limiter.acquire(session, source)
    try:
        result = await with_retry(fn)
    except (TransientConnectorError, NonTransientConnectorError) as exc:
        await _rate_limiter.record_failure(session, source, str(exc))
        raise
    await _rate_limiter.record_success(session, source)
    return result
