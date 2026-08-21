import pytest
from sqlalchemy.exc import IntegrityError

from week_4_5_mcp.db.models import Customer


async def test_duplicate_source_external_id_rejected(session):
    external_id = "TEST-DUP-CUST-001"
    session.add(Customer(external_id=external_id, source="acme", name="Test One", status="active"))
    await session.flush()

    session.add(Customer(external_id=external_id, source="acme", name="Test Two", status="active"))
    with pytest.raises(IntegrityError):
        await session.flush()
