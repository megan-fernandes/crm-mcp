async def test_low_risk_no_confirmation_required(client):
    result = await client.call_tool(
        "bulk_update_customer_status_preview",
        {"current_status": "active", "new_status": "inactive", "source": "acme", "limit": 5},
    )
    assert result.data.risk == "low"
    assert result.data.confirmation_required is False
    assert result.data.blocked is False
    assert result.data.records_affected == 5


async def test_elevated_risk_requires_confirmation(client):
    result = await client.call_tool(
        "bulk_update_customer_status_preview",
        {"current_status": "inactive", "new_status": "active", "source": "acme", "limit": 50},
    )
    assert result.data.risk == "elevated"
    assert result.data.confirmation_required is True
    assert result.data.blocked is False
    assert result.data.records_affected == 50


async def test_large_mutation_is_blocked(client):
    result = await client.call_tool("bulk_update_customer_status_preview", {"current_status": "inactive", "new_status": "active"})
    assert result.data.records_matched >= 150
    assert result.data.risk == "blocked"
    assert result.data.blocked is True
    assert result.data.records_affected == 0


async def test_preview_never_mutates(client):
    before = await client.call_tool("bulk_update_customer_status_preview", {"current_status": "inactive", "new_status": "active"})
    after = await client.call_tool("bulk_update_customer_status_preview", {"current_status": "inactive", "new_status": "active"})
    assert before.data.records_matched == after.data.records_matched
