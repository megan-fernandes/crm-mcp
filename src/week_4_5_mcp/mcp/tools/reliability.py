from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from week_4_5_mcp.connectors import all_sources, failures
from week_4_5_mcp.db.models import ConnectorState
from week_4_5_mcp.db.session import get_sessionmaker
from week_4_5_mcp.mcp.instance import mcp
from week_4_5_mcp.mcp_schemas import ConnectorHealth, RateLimitState, RetryPolicyInfo
from week_4_5_mcp.services.retry import get_retry_policy as _get_retry_policy

_SEEDED_RATE_LIMITS = {"acme": 100, "legacy": 20}


def _to_health(state: ConnectorState) -> ConnectorHealth:
    return ConnectorHealth(
        source=state.source,
        rate_limit=state.rate_limit,
        requests_remaining=state.requests_remaining,
        reset_at=state.reset_at,
        consecutive_failures=state.consecutive_failures,
        last_error=state.last_error,
        last_error_at=state.last_error_at,
    )


@mcp.tool()
async def get_connector_health(source: str | None = None) -> dict[str, ConnectorHealth]:
    """
    Return connector reliability state: rate-limit status, consecutive failures, and last error.

    Omit `source` to see health for every configured connector. Read-only. Never returns
    credentials or connection strings.
    """
    async with get_sessionmaker()() as session:
        sources = [source] if source is not None else all_sources()
        rows = list(await session.scalars(select(ConnectorState).where(ConnectorState.source.in_(sources))))
        await session.commit()
        return {row.source: _to_health(row) for row in rows}


@mcp.tool()
def get_retry_policy() -> RetryPolicyInfo:
    """
    Return the active retry policy: max attempts, backoff parameters, and which HTTP-style status
    codes are treated as transient (retried) versus non-transient (never retried).
    """
    return _get_retry_policy()


@mcp.tool()
async def get_rate_limit_state(source: str) -> RateLimitState:
    """
    Return the current rate-limit counters for one connector: configured limit, requests
    remaining in the current window, and when that window resets.
    """
    async with get_sessionmaker()() as session:
        state = await session.scalar(select(ConnectorState).where(ConnectorState.source == source))
        await session.commit()
        if state is None:
            return RateLimitState(source=source, rate_limit=None, requests_remaining=None, reset_at=None)
        return RateLimitState(source=source, rate_limit=state.rate_limit, requests_remaining=state.requests_remaining, reset_at=state.reset_at)


@mcp.tool()
async def reset_connector_state(source: str | None = None) -> dict[str, str]:
    """
    DEVELOPMENT-ONLY diagnostic tool. Resets mock connector rate-limit/failure state back to its
    seeded defaults and clears any queued failure-injection scenarios. Do not expose this tool in
    a production configuration -- it exists purely to reset the POC between reliability demos.
    """
    async with get_sessionmaker()() as session:
        sources = [source] if source is not None else all_sources()
        now = datetime.now(timezone.utc)
        for src in sources:
            state = await session.scalar(select(ConnectorState).where(ConnectorState.source == src))
            if state is None:
                continue
            state.rate_limit = _SEEDED_RATE_LIMITS.get(src, state.rate_limit)
            state.requests_remaining = state.rate_limit
            state.reset_at = now + timedelta(minutes=1)
            state.consecutive_failures = 0
            state.last_error = None
            state.last_error_at = None
            failures.reset(src)
        await session.commit()
        return {src: "reset" for src in sources}
