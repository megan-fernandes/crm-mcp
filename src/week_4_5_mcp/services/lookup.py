from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.db.models import Customer, Order


async def resolve_customer(session: AsyncSession, customer_id: UUID) -> Customer:
    customer = await session.get(Customer, customer_id)
    if customer is None:
        raise LookupError(f"Customer {customer_id} not found")
    return customer


async def resolve_order(session: AsyncSession, order_id: UUID) -> Order:
    order = await session.get(Order, order_id)
    if order is None:
        raise LookupError(f"Order {order_id} not found")
    return order
