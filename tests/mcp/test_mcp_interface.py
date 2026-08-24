REQUIRED_TOOLS = {
    "search_customers",
    "get_customer",
    "search_orders",
    "get_order",
    "get_connector_capabilities",
    "compare_connector_capabilities",
    "get_connector_health",
    "get_retry_policy",
    "get_rate_limit_state",
    "preview_order_cancellation",
    "confirm_order_cancellation",
    "update_customer",
    "bulk_update_customer_status_preview",
    "get_operation",
    "get_audit_log",
    "rollback_operation",
    "reset_connector_state",
}

REQUIRED_RESOURCE_TEMPLATES = {
    "crm://customers/{customer_id}",
    "crm://orders/{order_id}",
    "crm://connectors/{source}/capabilities",
    "crm://connectors/{source}/health",
    "crm://operations/{operation_id}",
    "crm://operations/{operation_id}/audit",
}

REQUIRED_STATIC_RESOURCES = {"crm://connectors", "crm://policy/safe-writes"}

REQUIRED_PROMPTS = {
    "investigate_customer",
    "safe_cancel_order",
    "investigate_connector_incident",
    "review_bulk_change",
}


async def test_all_required_tools_discoverable(client):
    tools = await client.list_tools()
    assert REQUIRED_TOOLS <= {t.name for t in tools}


async def test_tool_schemas_have_typed_arguments(client):
    tools = {t.name: t for t in await client.list_tools()}
    schema = tools["search_customers"].inputSchema
    assert "page_size" in schema["properties"]


async def test_all_required_resources_discoverable(client):
    resources = await client.list_resources()
    templates = await client.list_resource_templates()
    assert REQUIRED_STATIC_RESOURCES <= {str(r.uri) for r in resources}
    assert REQUIRED_RESOURCE_TEMPLATES <= {t.uriTemplate for t in templates}


async def test_all_required_prompts_discoverable(client):
    prompts = await client.list_prompts()
    names = {p.name for p in prompts}
    assert REQUIRED_PROMPTS <= names


async def test_prompt_returns_expected_instructions(client):
    result = await client.get_prompt("safe_cancel_order", {"order_id": "some-order-id"})
    text = result.messages[0].content.text
    assert "CONFIRM" in text
    assert "confirm_order_cancellation" in text
