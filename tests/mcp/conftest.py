from collections.abc import AsyncIterator

import pytest_asyncio
from fastmcp import Client

from week_4_5_mcp.mcp import mcp


@pytest_asyncio.fixture
async def client() -> AsyncIterator[Client]:
    async with Client(mcp) as c:
        yield c
