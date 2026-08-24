from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.db.models import ConnectorState
from week_4_5_mcp.errors import RateLimitExceededError


class RateLimitManager:
    async def acquire(self, session: AsyncSession, source: str) -> None:
        state = await session.scalar(select(ConnectorState).where(ConnectorState.source == source))
        if state is None or state.rate_limit is None:
            return

        now = datetime.now(timezone.utc)
        if state.reset_at is None or now >= state.reset_at:
            state.requests_remaining = state.rate_limit
            state.reset_at = now + timedelta(minutes=1)

        if state.requests_remaining is not None and state.requests_remaining <= 0:
            await session.flush()
            raise RateLimitExceededError(source, state.reset_at.isoformat())

        if state.requests_remaining is not None:
            state.requests_remaining -= 1
        await session.flush()

    async def record_failure(self, session: AsyncSession, source: str, error_message: str) -> None:
        state = await session.scalar(select(ConnectorState).where(ConnectorState.source == source))
        if state is None:
            return
        state.consecutive_failures += 1
        state.last_error = error_message[:500]
        state.last_error_at = datetime.now(timezone.utc)
        await session.flush()

    async def record_success(self, session: AsyncSession, source: str) -> None:
        state = await session.scalar(select(ConnectorState).where(ConnectorState.source == source))
        if state is None:
            return
        state.consecutive_failures = 0
        await session.flush()
