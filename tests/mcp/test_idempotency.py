import pytest
from fastmcp.exceptions import ToolError


async def test_duplicate_request_executes_once(client):
    customers = await client.call_tool("search_customers", {"source": "acme", "status": "active", "page_size": 1})
    customer_id = str(customers.data.items[0].id)
    key = "test-idem-dup-001"

    r1 = await client.call_tool(
        "update_customer", {"customer_id": customer_id, "changes": {"phone": "+1-555-1111"}, "reason": "t", "idempotency_key": key}
    )
    r2 = await client.call_tool(
        "update_customer", {"customer_id": customer_id, "changes": {"phone": "+1-555-1111"}, "reason": "t", "idempotency_key": key}
    )
    assert r1.data.operation_id == r2.data.operation_id


async def test_same_key_different_payload_rejected(client):
    customers = await client.call_tool("search_customers", {"source": "acme", "status": "active", "page_size": 2})
    customer_id = str(customers.data.items[1].id)
    key = "test-idem-conflict-001"

    await client.call_tool(
        "update_customer", {"customer_id": customer_id, "changes": {"phone": "+1-555-2222"}, "reason": "t", "idempotency_key": key}
    )
    with pytest.raises(ToolError, match="different request"):
        await client.call_tool(
            "update_customer", {"customer_id": customer_id, "changes": {"phone": "+1-555-3333"}, "reason": "t", "idempotency_key": key}
        )


async def test_completed_operation_replay_returns_same_result(client):
    customers = await client.call_tool("search_customers", {"source": "legacy", "status": "active", "page_size": 1})
    customer_id = str(customers.data.items[0].id)
    key = "test-idem-replay-001"

    r1 = await client.call_tool(
        "update_customer", {"customer_id": customer_id, "changes": {"name": "Replay Test"}, "reason": "t", "idempotency_key": key}
    )
    r2 = await client.call_tool(
        "update_customer", {"customer_id": customer_id, "changes": {"name": "Replay Test"}, "reason": "t", "idempotency_key": key}
    )
    assert r1.data.after_state == r2.data.after_state
