import pytest
from fastmcp.exceptions import ToolError


async def test_preview_does_not_mutate(client):
    orders = await client.call_tool("search_orders", {"source": "acme", "status": "pending", "page_size": 1})
    order = orders.data.items[0]
    before = await client.call_tool("get_order", {"order_id": str(order.id)})
    await client.call_tool("preview_order_cancellation", {"order_id": str(order.id), "reason": "test"})
    after = await client.call_tool("get_order", {"order_id": str(order.id)})
    assert before.data.status == after.data.status


async def test_confirmation_mutates_and_completes(client):
    orders = await client.call_tool("search_orders", {"source": "acme", "status": "confirmed", "page_size": 1})
    order = orders.data.items[0]
    preview = await client.call_tool("preview_order_cancellation", {"order_id": str(order.id), "reason": "test"})
    result = await client.call_tool(
        "confirm_order_cancellation", {"operation_id": str(preview.data.operation_id), "confirmation_text": "CONFIRM"}
    )
    assert result.data.status == "completed"

    after = await client.call_tool("get_order", {"order_id": str(order.id)})
    assert after.data.status == "cancelled"


async def test_invalid_confirmation_text_rejected(client):
    orders = await client.call_tool("search_orders", {"source": "acme", "status": "processing", "page_size": 1})
    order = orders.data.items[0]
    preview = await client.call_tool("preview_order_cancellation", {"order_id": str(order.id), "reason": "test"})
    with pytest.raises(ToolError):
        await client.call_tool(
            "confirm_order_cancellation", {"operation_id": str(preview.data.operation_id), "confirmation_text": "yes please"}
        )
    # the order must remain untouched -- an invalid confirmation must never mutate
    after = await client.call_tool("get_order", {"order_id": str(order.id)})
    assert after.data.status == "processing"


async def test_audit_event_created_on_successful_write(client):
    orders = await client.call_tool("search_orders", {"source": "acme", "status": "shipped", "page_size": 1})
    order = orders.data.items[0]
    preview = await client.call_tool("preview_order_cancellation", {"order_id": str(order.id), "reason": "test"})
    await client.call_tool("confirm_order_cancellation", {"operation_id": str(preview.data.operation_id), "confirmation_text": "CONFIRM"})

    audit = await client.call_tool("get_audit_log", {"operation_id": str(preview.data.operation_id)})
    assert len(audit.data) >= 1
    assert audit.data[0].result == "success"
    assert audit.data[0].action == "order.cancel"
