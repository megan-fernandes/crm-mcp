import uuid
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from week_4_5_mcp.db.models import Order


async def test_order_requires_existing_customer(session):
    session.add(
        Order(
            external_id="TEST-ORD-ORPHAN",
            source="acme",
            customer_id=uuid.uuid4(),
            status="pending",
            total_amount=Decimal("10.00"),
            currency="USD",
        )
    )
    with pytest.raises(IntegrityError):
        await session.flush()
