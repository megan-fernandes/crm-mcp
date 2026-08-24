from uuid import UUID

from week_4_5_mcp.connectors import all_sources
from week_4_5_mcp.mcp.instance import mcp
from week_4_5_mcp.mcp.tools.capabilities import get_connector_capabilities
from week_4_5_mcp.mcp.tools.customers import get_customer
from week_4_5_mcp.mcp.tools.orders import get_order
from week_4_5_mcp.mcp.tools.reliability import get_connector_health
from week_4_5_mcp.mcp.tools.writes import get_audit_log, get_operation
from week_4_5_mcp.mcp_schemas import AuditEvent, CapabilityResult, ConnectorHealth, Customer, Order, OperationResult
from week_4_5_mcp.services import blast_radius as blast_radius_module
from week_4_5_mcp.services import safe_write


@mcp.resource("crm://customers/{customer_id}", mime_type="application/json")
async def customer_resource(customer_id: str) -> Customer:
    """Normalized customer record, addressed by the gateway's internal id."""
    return await get_customer(UUID(customer_id))


@mcp.resource("crm://orders/{order_id}", mime_type="application/json")
async def order_resource(order_id: str) -> Order:
    """Normalized order record (with customer id and line items), addressed by the gateway's internal id."""
    return await get_order(UUID(order_id))


@mcp.resource("crm://connectors", mime_type="application/json")
def connectors_resource() -> list[str]:
    """The configured connector sources."""
    return all_sources()


@mcp.resource("crm://connectors/{source}/capabilities", mime_type="application/json")
async def connector_capabilities_resource(source: str) -> CapabilityResult:
    """Capability matrix for one connector source."""
    return await get_connector_capabilities(source)


@mcp.resource("crm://connectors/{source}/health", mime_type="application/json")
async def connector_health_resource(source: str) -> ConnectorHealth:
    """Reliability state (rate limit, consecutive failures) for one connector source."""
    health_by_source = await get_connector_health(source)
    return health_by_source[source]


@mcp.resource("crm://operations/{operation_id}", mime_type="application/json")
async def operation_resource(operation_id: str) -> OperationResult:
    """Current state of a safe-write operation."""
    return await get_operation(UUID(operation_id))


@mcp.resource("crm://operations/{operation_id}/audit", mime_type="application/json")
async def operation_audit_resource(operation_id: str) -> list[AuditEvent]:
    """Audit events associated with one operation."""
    return await get_audit_log(operation_id=UUID(operation_id))


@mcp.resource("crm://policy/safe-writes", mime_type="application/json")
def safe_write_policy_resource() -> dict[str, object]:
    """The active safe-write policy: confirmation thresholds, keyword, and expiry."""
    return {
        "confirmation_required": True,
        "low_risk_max_records": blast_radius_module.LOW_RISK_MAX_RECORDS,
        "high_risk_max_records": blast_radius_module.HIGH_RISK_MAX_RECORDS,
        "blocked_above": blast_radius_module.HIGH_RISK_MAX_RECORDS,
        "confirmation_keyword": safe_write.CONFIRMATION_KEYWORD,
        "operation_expiry_minutes": safe_write.OPERATION_EXPIRY_MINUTES,
    }
