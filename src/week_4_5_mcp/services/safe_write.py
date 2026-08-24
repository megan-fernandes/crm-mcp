from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.db.models import Operation
from week_4_5_mcp.errors import (
    InvalidConfirmationError,
    OperationExpiredError,
    OperationNotFoundError,
)
from week_4_5_mcp.mcp_schemas import BlastRadiusResult

OPERATION_EXPIRY_MINUTES = 10
CONFIRMATION_KEYWORD = "CONFIRM"

# Whether a completed operation of this type can be rolled back.
REVERSIBLE_OPERATIONS = {"order.cancel", "customer.update"}

# Operation types that always require an explicit confirm step regardless of blast radius.
# (customer.update does not: a single-customer edit is always low blast-radius and auto-executes.)
ALWAYS_CONFIRM_OPERATIONS = {"order.cancel"}


def requires_confirmation(operation_type: str, blast_radius: BlastRadiusResult) -> bool:
    return operation_type in ALWAYS_CONFIRM_OPERATIONS or blast_radius.confirmation_required


async def create_operation(
    session: AsyncSession,
    *,
    operation_type: str,
    actor: str,
    target_type: str,
    target_id: UUID | None,
    before_state: dict[str, Any],
    proposed_after_state: dict[str, Any],
    blast_radius: BlastRadiusResult,
) -> Operation:
    now = datetime.now(timezone.utc)
    operation = Operation(
        operation_type=operation_type,
        actor=actor,
        target_type=target_type,
        target_id=target_id,
        status="rejected" if blast_radius.blocked else "awaiting_confirmation",
        dry_run=True,
        confirmation_required=requires_confirmation(operation_type, blast_radius),
        confirmed=False,
        before_state=before_state,
        after_state=None,
        metadata_={"proposed_after": proposed_after_state, "blast_radius": blast_radius.model_dump()},
        expires_at=now + timedelta(minutes=OPERATION_EXPIRY_MINUTES),
    )
    session.add(operation)
    await session.flush()
    return operation


async def load_operation(session: AsyncSession, operation_id: UUID) -> Operation:
    operation = await session.get(Operation, operation_id)
    if operation is None:
        raise OperationNotFoundError(f"Operation {operation_id} not found")
    return operation


async def validate_confirmation(session: AsyncSession, operation: Operation, confirmation_text: str) -> None:
    """Raises if the operation cannot be confirmed right now. Marks it expired in the DB if it just expired."""
    now = datetime.now(timezone.utc)
    if operation.expires_at is not None and now >= operation.expires_at and operation.status == "awaiting_confirmation":
        operation.status = "expired"
        await session.flush()

    if operation.status != "awaiting_confirmation":
        if operation.status == "expired":
            raise OperationExpiredError(f"Operation {operation.id} has expired; request a new preview")
        raise InvalidConfirmationError(f"Operation {operation.id} is not awaiting confirmation (status={operation.status!r})")

    if confirmation_text != CONFIRMATION_KEYWORD:
        raise InvalidConfirmationError(f"Confirmation text must be exactly {CONFIRMATION_KEYWORD!r}")


async def mark_confirmed_and_executing(session: AsyncSession, operation: Operation) -> None:
    operation.confirmed = True
    operation.confirmed_at = datetime.now(timezone.utc)
    operation.status = "executing"
    await session.flush()


async def mark_completed(session: AsyncSession, operation: Operation, after_state: dict[str, Any]) -> None:
    operation.after_state = after_state
    operation.status = "completed"
    operation.completed_at = datetime.now(timezone.utc)
    await session.flush()


async def mark_rejected(session: AsyncSession, operation: Operation) -> None:
    operation.status = "rejected"
    await session.flush()


async def mark_failed(session: AsyncSession, operation: Operation) -> None:
    operation.status = "failed"
    await session.flush()


async def mark_rolled_back(session: AsyncSession, operation: Operation) -> None:
    operation.status = "rolled_back"
    await session.flush()


async def find_operation_by_target(session: AsyncSession, target_id: UUID, operation_type: str, status: str) -> Operation | None:
    return await session.scalar(
        select(Operation)
        .where(Operation.target_id == target_id, Operation.operation_type == operation_type, Operation.status == status)
        .order_by(Operation.created_at.desc())
    )
