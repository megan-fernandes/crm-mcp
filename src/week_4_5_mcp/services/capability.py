from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.db.models import Capability
from week_4_5_mcp.errors import CapabilityNotSupportedError
from week_4_5_mcp.mcp_schemas import CapabilityResult


class CapabilityService:
    async def get_capabilities(self, session: AsyncSession, source: str) -> CapabilityResult:
        rows = list(await session.scalars(select(Capability).where(Capability.source == source)))
        return CapabilityResult(source=source, capabilities={row.capability: row.enabled for row in rows})

    async def require(self, session: AsyncSession, source: str, capability: str) -> None:
        enabled = await session.scalar(select(Capability.enabled).where(Capability.source == source, Capability.capability == capability))
        if not enabled:
            raise CapabilityNotSupportedError(f"{source!r} does not support {capability!r}")
