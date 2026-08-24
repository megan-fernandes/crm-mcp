from typing import Any
from uuid import UUID

from sqlalchemy import select

from week_4_5_mcp.connectors import all_sources, get_connector
from week_4_5_mcp.db.models import AuditLog
from week_4_5_mcp.db.session import get_sessionmaker
from week_4_5_mcp.errors import ConcurrentModificationError, NonReversibleOperationError
from week_4_5_mcp.mcp.instance import DEFAULT_ACTOR, mcp
from week_4_5_mcp.mcp_schemas import AuditEvent, BlastRadiusResult, OperationPreview, OperationResult
from week_4_5_mcp.services import blast_radius as blast_radius_module
from week_4_5_mcp.services import safe_write
from week_4_5_mcp.services.audit import AuditService
from week_4_5_mcp.services.capability import CapabilityService
from week_4_5_mcp.services.connector_call import call_connector
from week_4_5_mcp.services.idempotency import IdempotencyService, hash_request
from week_4_5_mcp.services.lookup import resolve_customer, resolve_order
from week_4_5_mcp.services.normalization import normalize_customer, normalize_order

_capabilities = CapabilityService()
_idempotency = IdempotencyService()
_audit = AuditService()

_ALLOWED_CUSTOMER_FIELDS = {"name", "email", "phone", "status"}
_CANCELLABLE_ORDER_STATUSES = {"pending", "confirmed", "processing", "shipped"}


def _operation_result(operation: Any) -> OperationResult:
    return OperationResult(
        operation_id=operation.id,
        status=operation.status,
        before_state=operation.before_state,
        after_state=operation.after_state,
        completed_at=operation.completed_at,
    )


@mcp.tool()
async def update_customer(customer_id: UUID, changes: dict[str, Any], reason: str, idempotency_key: str | None = None) -> OperationResult:
    """
    Update a customer's name, email, phone, and/or status, with capability checking, an
    idempotency guard, and an audit trail. `changes` may only contain: name, email, phone,
    status -- never id/external_id/source/created_at. A single customer edit is always
    low blast-radius, so this commits immediately (no separate confirmation step) unless the
    connector rejects it. Pass the same `idempotency_key` on retry to avoid a duplicate write.
    """
    disallowed = set(changes) - _ALLOWED_CUSTOMER_FIELDS
    if disallowed:
        raise ValueError(f"Cannot change fields: {sorted(disallowed)}. Allowed: {sorted(_ALLOWED_CUSTOMER_FIELDS)}")

    async with get_sessionmaker()() as session:
        customer_row = await resolve_customer(session, customer_id)
        source = customer_row.source
        await _capabilities.require(session, source, "customer.write")

        request_payload = {"tool": "update_customer", "customer_id": str(customer_id), "changes": changes}
        request_hash = hash_request(request_payload)
        key = idempotency_key or request_hash
        previous = await _idempotency.begin(session, key=key, operation="update_customer", request_hash=request_hash)
        if previous is not None:
            await session.commit()
            return OperationResult.model_validate(previous)

        connector = get_connector(source)
        raw_before = await call_connector(session, source, lambda: connector.get_customer(external_id=customer_row.external_id))
        before = normalize_customer(raw_before, source)
        blast_radius = blast_radius_module.assess(1, [source])

        operation = await safe_write.create_operation(
            session,
            operation_type="customer.update",
            actor=DEFAULT_ACTOR,
            target_type="customer",
            target_id=customer_id,
            before_state=before.model_dump(mode="json"),
            proposed_after_state=changes,
            blast_radius=blast_radius,
        )

        if safe_write.requires_confirmation("customer.update", blast_radius):
            await _idempotency.fail(session, key=key, operation="update_customer")
            await session.commit()
            return _operation_result(operation)

        await safe_write.mark_confirmed_and_executing(session, operation)
        raw_after = await call_connector(session, source, lambda: connector.update_customer(external_id=customer_row.external_id, changes=changes))
        after = normalize_customer(raw_after, source)
        await safe_write.mark_completed(session, operation, after.model_dump(mode="json"))
        await _audit.record(
            session,
            operation_id=operation.id,
            actor=DEFAULT_ACTOR,
            tool_name="update_customer",
            action="customer.update",
            target_type="customer",
            target_id=customer_id,
            arguments=request_payload,
            result="success",
            metadata={"reason": reason},
        )

        response = _operation_result(operation)
        await _idempotency.complete(session, key=key, operation="update_customer", response_payload=response.model_dump(mode="json"))
        await session.commit()
        return response


@mcp.tool()
async def preview_order_cancellation(order_id: UUID, reason: str) -> OperationPreview:
    """
    Preview cancelling an order WITHOUT cancelling it. Checks connector capability and current
    order state, calculates blast radius, and creates an operation awaiting explicit
    confirmation. Always call this before confirm_order_cancellation -- cancellation always
    requires a separate, explicit CONFIRM step regardless of blast radius. The returned
    operation_id expires after a few minutes; a new preview is required after that.
    """
    async with get_sessionmaker()() as session:
        order_row = await resolve_order(session, order_id)
        source = order_row.source
        await _capabilities.require(session, source, "order.cancel")

        connector = get_connector(source)
        raw_current = await call_connector(session, source, lambda: connector.get_order(external_id=order_row.external_id))
        current = normalize_order(raw_current, source)

        if current.status not in _CANCELLABLE_ORDER_STATUSES:
            blast_radius = blast_radius_module.assess(0, [source])
            operation = await safe_write.create_operation(
                session,
                operation_type="order.cancel",
                actor=DEFAULT_ACTOR,
                target_type="order",
                target_id=order_id,
                before_state=current.model_dump(mode="json"),
                proposed_after_state={"status": "cancelled"},
                blast_radius=blast_radius,
            )
            await safe_write.mark_rejected(session, operation)
            await session.commit()
            return OperationPreview(
                operation_id=operation.id,
                action="order.cancel",
                dry_run=True,
                requires_confirmation=False,
                allowed=False,
                before={"status": current.status},
                proposed_after={"status": "cancelled"},
                blast_radius=blast_radius,
                expires_at=None,
                reason_if_blocked=f"Order status {current.status!r} is not cancellable",
            )

        blast_radius = blast_radius_module.assess(1, [source])
        operation = await safe_write.create_operation(
            session,
            operation_type="order.cancel",
            actor=DEFAULT_ACTOR,
            target_type="order",
            target_id=order_id,
            before_state=current.model_dump(mode="json"),
            proposed_after_state={"status": "cancelled"},
            blast_radius=blast_radius,
        )
        await session.commit()
        return OperationPreview(
            operation_id=operation.id,
            action="order.cancel",
            dry_run=True,
            requires_confirmation=True,
            allowed=True,
            before={"status": current.status},
            proposed_after={"status": "cancelled"},
            blast_radius=blast_radius,
            expires_at=operation.expires_at,
            reason_if_blocked=None,
        )


@mcp.tool()
async def confirm_order_cancellation(operation_id: UUID, confirmation_text: str) -> OperationResult:
    """
    Confirm and execute an order cancellation previously created by preview_order_cancellation.

    `confirmation_text` must be exactly "CONFIRM" -- no other phrasing is accepted as
    authorization, regardless of how the caller phrases agreement. Re-reads the order's current
    state and refuses with a concurrency error if it changed since the preview. Rejects expired
    or already-resolved operations. On success, cancels the order and writes an audit event.
    """
    async with get_sessionmaker()() as session:
        operation = await safe_write.load_operation(session, operation_id)
        await safe_write.validate_confirmation(session, operation, confirmation_text)

        order_row = await resolve_order(session, operation.target_id)
        source = order_row.source
        connector = get_connector(source)
        raw_current = await call_connector(session, source, lambda: connector.get_order(external_id=order_row.external_id))
        current = normalize_order(raw_current, source)

        if current.status != operation.before_state.get("status"):
            await safe_write.mark_rejected(session, operation)
            await session.commit()
            raise ConcurrentModificationError(
                f"Order status changed from {operation.before_state.get('status')!r} to {current.status!r} since preview; request a new preview"
            )

        await _capabilities.require(session, source, "order.cancel")
        await safe_write.mark_confirmed_and_executing(session, operation)

        raw_after = await call_connector(session, source, lambda: connector.cancel_order(external_id=order_row.external_id))
        after = normalize_order(raw_after, source)
        await safe_write.mark_completed(session, operation, after.model_dump(mode="json"))
        await _audit.record(
            session,
            operation_id=operation.id,
            actor=DEFAULT_ACTOR,
            tool_name="confirm_order_cancellation",
            action="order.cancel",
            target_type="order",
            target_id=operation.target_id,
            arguments={"operation_id": str(operation_id)},
            result="success",
        )
        await session.commit()
        return _operation_result(operation)


@mcp.tool()
async def bulk_update_customer_status_preview(
    current_status: str, new_status: str, source: str | None = None, limit: int | None = None, reason: str = ""
) -> BlastRadiusResult:
    """
    Calculate the blast radius of changing every customer matching `current_status` (optionally
    scoped to one connector `source`, optionally capped at `limit` records) to `new_status`.

    NEVER mutates data -- there is no corresponding confirm tool for bulk changes in this POC;
    this exists specifically to demonstrate blast-radius protection blocking large mutations
    (the seed data includes 150+ inactive customers so this can be exercised end to end).
    """
    async with get_sessionmaker()() as session:
        sources_to_check = [source] if source is not None else all_sources()
        sources_affected: list[str] = []
        total_matched = 0
        for src in sources_to_check:
            connector = get_connector(src)
            count = await call_connector(session, src, lambda c=connector: c.count_customers_by_status(status=current_status))
            if count > 0:
                sources_affected.append(src)
                total_matched += count
        await session.commit()

        affected = min(total_matched, limit) if limit is not None else total_matched
        return blast_radius_module.assess(total_matched, sources_affected, records_affected=affected)


@mcp.tool()
async def get_operation(operation_id: UUID) -> OperationResult:
    """
    Fetch the current state of a safe-write operation (preview, confirmation, or completed
    write). Read-only. Never exposes secrets.
    """
    async with get_sessionmaker()() as session:
        operation = await safe_write.load_operation(session, operation_id)
        return _operation_result(operation)


@mcp.tool()
async def get_audit_log(operation_id: UUID | None = None, target_id: UUID | None = None, limit: int = 50) -> list[AuditEvent]:
    """
    Read the append-only audit trail, optionally filtered by operation or target. Read-only --
    there is no tool to update or delete audit entries.
    """
    async with get_sessionmaker()() as session:
        stmt = select(AuditLog)
        if operation_id is not None:
            stmt = stmt.where(AuditLog.operation_id == operation_id)
        if target_id is not None:
            stmt = stmt.where(AuditLog.target_id == target_id)
        stmt = stmt.order_by(AuditLog.created_at.desc()).limit(limit)
        rows = list(await session.scalars(stmt))
        return [
            AuditEvent(
                id=row.id,
                operation_id=row.operation_id,
                actor=row.actor,
                tool_name=row.tool_name,
                action=row.action,
                target_type=row.target_type,
                target_id=row.target_id,
                result=row.result,
                created_at=row.created_at,
                metadata=row.metadata_,
            )
            for row in rows
        ]


@mcp.tool()
async def rollback_operation(operation_id: UUID, reason: str) -> OperationResult:
    """
    Roll back a completed, reversible operation back to its pre-operation state.

    Only completed operations of a reversible type (order.cancel, customer.update) can be
    rolled back, and only if nothing has changed the target since the operation completed --
    otherwise this refuses with a concurrency error rather than overwriting newer state. This
    is not a hard delete; it only ever restores a prior recorded state.
    """
    async with get_sessionmaker()() as session:
        original = await safe_write.load_operation(session, operation_id)
        if original.status != "completed":
            raise NonReversibleOperationError(f"Operation {operation_id} is not completed (status={original.status!r})")
        if original.operation_type not in safe_write.REVERSIBLE_OPERATIONS:
            raise NonReversibleOperationError(f"Operation type {original.operation_type!r} is not reversible")
        if not original.before_state:
            raise NonReversibleOperationError("Original operation has no before_state to roll back to")

        if original.operation_type == "order.cancel":
            order_row = await resolve_order(session, original.target_id)
            source = order_row.source
            connector = get_connector(source)
            raw_current = await call_connector(session, source, lambda: connector.get_order(external_id=order_row.external_id))
            current = normalize_order(raw_current, source)
            if current.status != original.after_state.get("status"):
                raise ConcurrentModificationError("Order state changed since the original operation; refusing to roll back")

            await _capabilities.require(session, source, "order.cancel")
            restored_status = original.before_state["status"]
            raw_restored = await call_connector(
                session, source, lambda: connector.set_order_status(external_id=order_row.external_id, status=restored_status, cancelled_at=None)
            )
            restored = normalize_order(raw_restored, source)
            after_state = restored.model_dump(mode="json")

        else:  # customer.update
            customer_row = await resolve_customer(session, original.target_id)
            source = customer_row.source
            connector = get_connector(source)
            raw_current = await call_connector(session, source, lambda: connector.get_customer(external_id=customer_row.external_id))
            current = normalize_customer(raw_current, source)
            if current.model_dump(mode="json") != original.after_state:
                raise ConcurrentModificationError("Customer state changed since the original operation; refusing to roll back")

            await _capabilities.require(session, source, "customer.write")
            restore_changes = {field: original.before_state[field] for field in _ALLOWED_CUSTOMER_FIELDS if field in original.before_state}
            raw_restored = await call_connector(
                session, source, lambda: connector.update_customer(external_id=customer_row.external_id, changes=restore_changes)
            )
            restored = normalize_customer(raw_restored, source)
            after_state = restored.model_dump(mode="json")

        original.after_state = after_state
        await safe_write.mark_rolled_back(session, original)
        await _audit.record(
            session,
            operation_id=original.id,
            actor=DEFAULT_ACTOR,
            tool_name="rollback_operation",
            action=f"{original.operation_type}.rollback",
            target_type=original.target_type,
            target_id=original.target_id,
            arguments={"operation_id": str(operation_id), "reason": reason},
            result="success",
        )
        await session.commit()
        return OperationResult(operation_id=original.id, status=original.status, before_state=original.before_state, after_state=after_state, completed_at=original.completed_at)
