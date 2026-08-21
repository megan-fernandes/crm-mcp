import uuid
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from week_4_5_mcp.db.models import OrderItem


async def test_order_item_requires_existing_order_and_product(session):
    session.add(
        OrderItem(
            order_id=uuid.uuid4(),
            product_id=uuid.uuid4(),
            quantity=1,
            unit_price=Decimal("10.00"),
            line_total=Decimal("10.00"),
        )
    )
    with pytest.raises(IntegrityError):
        await session.flush()
