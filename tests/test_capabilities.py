import pytest
from sqlalchemy.exc import IntegrityError

from week_4_5_mcp.db.models import Capability


async def test_duplicate_source_capability_rejected(session):
    session.add(Capability(source="acme", capability="test.capability"))
    await session.flush()

    session.add(Capability(source="acme", capability="test.capability"))
    with pytest.raises(IntegrityError):
        await session.flush()
