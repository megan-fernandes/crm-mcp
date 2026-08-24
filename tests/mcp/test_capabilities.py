import pytest
from fastmcp.exceptions import ToolError


async def test_acme_supports_order_cancel(client):
    result = await client.call_tool("get_connector_capabilities", {"source": "acme"})
    assert result.data.capabilities["order.cancel"] is True


async def test_legacy_does_not_support_order_cancel(client):
    result = await client.call_tool("get_connector_capabilities", {"source": "legacy"})
    assert result.data.capabilities["order.cancel"] is False


async def test_compare_connector_capabilities(client):
    result = await client.call_tool("compare_connector_capabilities", {"sources": ["acme", "legacy"]})
    assert result.data["acme"].capabilities["order.cancel"] is True
    assert result.data["legacy"].capabilities["order.cancel"] is False


async def test_legacy_order_cancellation_preview_rejected(client):
    orders = await client.call_tool("search_orders", {"source": "legacy", "status": "confirmed", "page_size": 1})
    order = orders.data.items[0]
    with pytest.raises(ToolError, match="does not support"):
        await client.call_tool("preview_order_cancellation", {"order_id": str(order.id), "reason": "test"})
