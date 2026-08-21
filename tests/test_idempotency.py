import pytest
from sqlalchemy.exc import IntegrityError

from week_4_5_mcp.db.models import IdempotencyKey


async def test_duplicate_key_operation_rejected(session):
    session.add(
        IdempotencyKey(key="test-key-001", operation="create_order", request_hash="hash-one", status="pending")
    )
    await session.flush()

    session.add(
        IdempotencyKey(key="test-key-001", operation="create_order", request_hash="hash-two", status="pending")
    )
    with pytest.raises(IntegrityError):
        await session.flush()
