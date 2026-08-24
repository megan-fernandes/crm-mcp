import pytest
from fastmcp.exceptions import ToolError


async def test_acme_cursor_pagination_advances(client):
    page1 = await client.call_tool("search_customers", {"source": "acme", "page_size": 5})
    assert len(page1.data.items) == 5
    assert page1.data.pagination.has_more is True
    assert page1.data.pagination.next_cursor is not None

    page2 = await client.call_tool(
        "search_customers", {"source": "acme", "page_size": 5, "cursor": page1.data.pagination.next_cursor}
    )
    ids_page1 = {c.external_id for c in page1.data.items}
    ids_page2 = {c.external_id for c in page2.data.items}
    assert ids_page1.isdisjoint(ids_page2)


async def test_legacy_page_pagination_advances(client):
    page1 = await client.call_tool("search_customers", {"source": "legacy", "page_size": 5})
    page2 = await client.call_tool(
        "search_customers", {"source": "legacy", "page_size": 5, "cursor": page1.data.pagination.next_cursor}
    )
    ids_page1 = {c.external_id for c in page1.data.items}
    ids_page2 = {c.external_id for c in page2.data.items}
    assert ids_page1.isdisjoint(ids_page2)


async def test_final_page_has_no_more(client):
    result = await client.call_tool("search_customers", {"source": "acme", "page_size": 1000})
    assert result.data.pagination.has_more is False
    assert result.data.pagination.next_cursor is None


async def test_response_shape_is_normalized_regardless_of_source(client):
    acme = await client.call_tool("search_customers", {"source": "acme", "page_size": 1})
    legacy = await client.call_tool("search_customers", {"source": "legacy", "page_size": 1})
    assert set(acme.data.items[0].__dict__) == set(legacy.data.items[0].__dict__)
    assert hasattr(acme.data.pagination, "next_cursor")
    assert hasattr(legacy.data.pagination, "next_cursor")


async def test_invalid_cursor_is_rejected(client):
    with pytest.raises(ToolError):
        await client.call_tool("search_customers", {"source": "acme", "cursor": "not-a-valid-cursor!!"})


async def test_page_size_is_clamped_to_bounds(client):
    too_big = await client.call_tool("search_customers", {"source": "legacy", "page_size": 10_000})
    assert len(too_big.data.items) <= 200
