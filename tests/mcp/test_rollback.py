import pytest
from fastmcp.exceptions import ToolError

from week_4_5_mcp.db.models import Order
from week_4_5_mcp.db.session import get_sessionmaker


async def test_successful_rollback_restores_prior_state(client):
    orders = await client.call_tool("search_orders", {"source": "acme", "status": "pending", "page_size": 1})
    order = orders.data.items[0]
    original_status = order.status

    preview = await client.call_tool("preview_order_cancellation", {"order_id": str(order.id), "reason": "test"})
    confirmed = await client.call_tool(
        "confirm_order_cancellation", {"operation_id": str(preview.data.operation_id), "confirmation_text": "CONFIRM"}
    )
    assert confirmed.data.status == "completed"

    rolled_back = await client.call_tool("rollback_operation", {"operation_id": str(preview.data.operation_id), "reason": "undo test"})
    assert rolled_back.data.status == "rolled_back"

    after = await client.call_tool("get_order", {"order_id": str(order.id)})
    assert after.data.status == original_status


async def test_rollback_of_unconfirmed_operation_rejected(client):
    orders = await client.call_tool("search_orders", {"source": "acme", "status": "confirmed", "page_size": 1})
    order = orders.data.items[0]
    preview = await client.call_tool("preview_order_cancellation", {"order_id": str(order.id), "reason": "test"})
    # never confirmed -- still awaiting_confirmation, not completed
    with pytest.raises(ToolError):
        await client.call_tool("rollback_operation", {"operation_id": str(preview.data.operation_id), "reason": "test"})


async def test_rollback_detects_conflicting_state(client):
    orders = await client.call_tool("search_orders", {"source": "acme", "status": "processing", "page_size": 1})
    order = orders.data.items[0]
    preview = await client.call_tool("preview_order_cancellation", {"order_id": str(order.id), "reason": "test"})
    confirmed = await client.call_tool(
        "confirm_order_cancellation", {"operation_id": str(preview.data.operation_id), "confirmation_text": "CONFIRM"}
    )
    assert confirmed.data.status == "completed"

    # simulate another process changing the order after cancellation completed
    async with get_sessionmaker()() as session:
        row = await session.get(Order, order.id)
        row.status = "delivered"
        await session.commit()

    with pytest.raises(ToolError):
        await client.call_tool("rollback_operation", {"operation_id": str(preview.data.operation_id), "reason": "test"})
