import asyncio
import random
from collections.abc import Awaitable, Callable
from typing import TypeVar

from week_4_5_mcp.connectors.failures import NON_RETRYABLE_STATUSES, TRANSIENT_STATUSES
from week_4_5_mcp.errors import TransientConnectorError
from week_4_5_mcp.mcp_schemas import RetryPolicyInfo

MAX_ATTEMPTS = 3
BASE_DELAY_SECONDS = 0.5
MAX_DELAY_SECONDS = 8.0
JITTER = True

T = TypeVar("T")


def get_retry_policy() -> RetryPolicyInfo:
    return RetryPolicyInfo(
        max_attempts=MAX_ATTEMPTS,
        base_delay_seconds=BASE_DELAY_SECONDS,
        max_delay_seconds=MAX_DELAY_SECONDS,
        jitter=JITTER,
        retryable_statuses=sorted(TRANSIENT_STATUSES),
        non_retryable_statuses=sorted(NON_RETRYABLE_STATUSES),
    )


async def with_retry(fn: Callable[[], Awaitable[T]]) -> T:
    """Call `fn`, retrying on TransientConnectorError with exponential backoff + jitter.
    Non-transient errors propagate immediately without retry."""
    for attempt in range(MAX_ATTEMPTS):
        try:
            return await fn()
        except TransientConnectorError:
            if attempt == MAX_ATTEMPTS - 1:
                raise
            delay = min(MAX_DELAY_SECONDS, BASE_DELAY_SECONDS * (2**attempt))
            if JITTER:
                delay = random.uniform(0, delay)
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")
