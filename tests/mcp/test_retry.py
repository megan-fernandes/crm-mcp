import pytest
from fastmcp.exceptions import ToolError

from week_4_5_mcp.connectors import failures


async def test_transient_503_is_retried_then_succeeds(client):
    failures.reset("acme")
    failures.queue_failures("acme", [503, 503])
    result = await client.call_tool("search_customers", {"source": "acme", "page_size": 1})
    assert len(result.data.items) == 1
    failures.reset("acme")


async def test_429_is_retried(client):
    failures.reset("acme")
    failures.queue_failures("acme", [429])
    result = await client.call_tool("search_customers", {"source": "acme", "page_size": 1})
    assert len(result.data.items) == 1
    failures.reset("acme")


async def test_non_transient_400_is_not_retried(client):
    failures.reset("acme")
    failures.queue_failures("acme", [400])
    with pytest.raises(ToolError):
        await client.call_tool("search_customers", {"source": "acme", "page_size": 1})
    failures.reset("acme")


async def test_max_attempts_exceeded_raises(client):
    failures.reset("acme")
    failures.queue_failures("acme", [503, 503, 503, 503])
    with pytest.raises(ToolError):
        await client.call_tool("search_customers", {"source": "acme", "page_size": 1})
    failures.reset("acme")


async def test_retry_policy_is_reported(client):
    result = await client.call_tool("get_retry_policy", {})
    assert result.data.max_attempts == 3
    assert 503 in result.data.retryable_statuses
    assert 400 in result.data.non_retryable_statuses
