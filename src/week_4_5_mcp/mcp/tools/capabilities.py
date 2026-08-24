from week_4_5_mcp.db.session import get_sessionmaker
from week_4_5_mcp.mcp.instance import mcp
from week_4_5_mcp.mcp_schemas import CapabilityResult
from week_4_5_mcp.services.capability import CapabilityService

_capabilities = CapabilityService()


@mcp.tool()
async def get_connector_capabilities(source: str) -> CapabilityResult:
    """
    Return which CRM capabilities are enabled for a connector source (e.g. whether 'acme'
    supports order.cancel). Always check this before attempting a write against a source you
    have not already confirmed supports it -- capabilities differ between connectors and must
    never be hard-coded by the caller.
    """
    async with get_sessionmaker()() as session:
        result = await _capabilities.get_capabilities(session, source)
        await session.commit()
        return result


@mcp.tool()
async def compare_connector_capabilities(sources: list[str]) -> dict[str, CapabilityResult]:
    """
    Return the capability matrix for multiple connector sources side by side, keyed by source.

    Use this to compare what different upstream CRMs support before deciding which one to act on.
    """
    async with get_sessionmaker()() as session:
        results = {source: await _capabilities.get_capabilities(session, source) for source in sources}
        await session.commit()
        return results
