import hashlib
import json
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.db.models import AuditLog


def hash_arguments(arguments: dict[str, Any]) -> str:
    normalized = json.dumps(arguments, sort_keys=True, default=str)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class AuditService:
    async def record(
        self,
        session: AsyncSession,
        *,
        operation_id: UUID | None,
        actor: str,
        tool_name: str,
        action: str,
        target_type: str | None,
        target_id: UUID | None,
        arguments: dict[str, Any],
        result: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        session.add(
            AuditLog(
                operation_id=operation_id,
                actor=actor,
                tool_name=tool_name,
                action=action,
                target_type=target_type,
                target_id=target_id,
                arguments_hash=hash_arguments(arguments),
                result=result,
                metadata_=metadata,
            )
        )
        await session.flush()
