import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.db.models import IdempotencyKey
from week_4_5_mcp.errors import IdempotencyConflictError


def hash_request(payload: dict[str, Any]) -> str:
    normalized = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class IdempotencyService:
    async def begin(self, session: AsyncSession, *, key: str, operation: str, request_hash: str) -> dict[str, Any] | None:
        """Returns the previously completed response if this (key, operation, request) already ran.
        Raises IdempotencyConflictError if the key was reused with a different request, or is
        currently in flight. Otherwise records a pending attempt and returns None (caller should proceed)."""
        existing = await session.scalar(select(IdempotencyKey).where(IdempotencyKey.key == key, IdempotencyKey.operation == operation))
        if existing is None:
            session.add(IdempotencyKey(key=key, operation=operation, request_hash=request_hash, status="pending"))
            await session.flush()
            return None

        if existing.request_hash != request_hash:
            raise IdempotencyConflictError(f"Idempotency key {key!r} was already used with a different request")
        if existing.status == "completed":
            return existing.response_payload
        if existing.status == "pending":
            raise IdempotencyConflictError(f"Idempotency key {key!r} is already being processed")

        existing.status = "pending"  # previous attempt failed; allow a fresh one
        await session.flush()
        return None

    async def complete(self, session: AsyncSession, *, key: str, operation: str, response_payload: dict[str, Any]) -> None:
        existing = await session.scalar(select(IdempotencyKey).where(IdempotencyKey.key == key, IdempotencyKey.operation == operation))
        if existing is not None:
            existing.status = "completed"
            existing.response_payload = response_payload

    async def fail(self, session: AsyncSession, *, key: str, operation: str) -> None:
        existing = await session.scalar(select(IdempotencyKey).where(IdempotencyKey.key == key, IdempotencyKey.operation == operation))
        if existing is not None:
            existing.status = "failed"
