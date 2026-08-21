from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.api.pagination import decode_cursor, encode_cursor
from week_4_5_mcp.api.schemas import CustomerOut, CustomerPage, CustomerUpdate, OrderItemOut, OrderOut, OrderPage
from week_4_5_mcp.db.models import Customer, Order, OrderItem, Product
from week_4_5_mcp.db.session import get_session

# Path/body ids are Acme's own external_id, not the gateway's internal UUID --
# a real upstream CRM has no concept of our internal id.
SOURCE = "acme"
_TERMINAL_ORDER_STATUSES = {"delivered", "cancelled"}
DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 200

app = FastAPI(title="Acme CRM")

DbSession = Annotated[AsyncSession, Depends(get_session)]
Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)]


def _customer_out(customer: Customer) -> CustomerOut:
    return CustomerOut(
        id=customer.external_id,
        name=customer.name,
        email=customer.email,
        phone=customer.phone,
        status=customer.status, # type: ignore
        created_at=customer.created_at,
        updated_at=customer.updated_at,
    )


async def _get_customer_or_404(db: AsyncSession, customer_id: str) -> Customer:
    customer = await db.scalar(select(Customer).where(Customer.source == SOURCE, Customer.external_id == customer_id))
    if customer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Customer {customer_id!r} not found")
    return customer


async def _get_order_or_404(db: AsyncSession, order_id: str) -> Order:
    order = await db.scalar(select(Order).where(Order.external_id == order_id))
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Order {order_id!r} not found")
    return order


async def _order_out(db: AsyncSession, order: Order, customer_external_id: str) -> OrderOut:
    rows = await db.execute(
        select(OrderItem, Product.external_id)
        .join(Product, Product.id == OrderItem.product_id)
        .where(OrderItem.order_id == order.id)
    )
    items = [
        OrderItemOut(product_id=product_external_id, quantity=item.quantity, unit_price=item.unit_price, line_total=item.line_total)
        for item, product_external_id in rows
    ]
    return OrderOut(
        id=order.external_id,
        customer_id=customer_external_id,
        status=order.status,# type: ignore
        total_amount=order.total_amount,
        currency=order.currency,
        created_at=order.created_at,
        updated_at=order.updated_at,
        cancelled_at=order.cancelled_at,
        items=items,
    )


@app.get("/customers", response_model=CustomerPage)
async def list_customers(db: DbSession, limit: Limit = DEFAULT_PAGE_LIMIT, cursor: str | None = None) -> CustomerPage:
    query = select(Customer).where(Customer.source == SOURCE)
    if cursor is not None:
        query = query.where(Customer.external_id > decode_cursor(cursor))
    query = query.order_by(Customer.external_id).limit(limit + 1)

    rows = list(await db.scalars(query))
    page, has_more = rows[:limit], len(rows) > limit
    next_cursor = encode_cursor(page[-1].external_id) if has_more else None
    return CustomerPage(items=[_customer_out(customer) for customer in page], next_cursor=next_cursor)


@app.get("/customers/{customer_id}", response_model=CustomerOut)
async def get_customer(customer_id: str, db: DbSession) -> CustomerOut:
    return _customer_out(await _get_customer_or_404(db, customer_id))


@app.patch("/customers/{customer_id}", response_model=CustomerOut)
async def update_customer(customer_id: str, payload: CustomerUpdate, db: DbSession) -> CustomerOut:
    customer = await _get_customer_or_404(db, customer_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(customer, field, value)
    await db.commit()
    await db.refresh(customer)
    return _customer_out(customer)


@app.get("/orders", response_model=OrderPage)
async def list_orders(db: DbSession, limit: Limit = DEFAULT_PAGE_LIMIT, cursor: str | None = None) -> OrderPage:
    query = select(Order)
    if cursor is not None:
        query = query.where(Order.external_id > decode_cursor(cursor))
    query = query.order_by(Order.external_id).limit(limit + 1)

    rows = list(await db.scalars(query))
    page, has_more = rows[:limit], len(rows) > limit
    next_cursor = encode_cursor(page[-1].external_id) if has_more else None

    customers_by_id = {
        customer.id: customer.external_id
        for customer in await db.scalars(select(Customer).where(Customer.id.in_({order.customer_id for order in page})))
    } if page else {}
    items = [await _order_out(db, order, customers_by_id[order.customer_id]) for order in page]
    return OrderPage(items=items, next_cursor=next_cursor)


@app.get("/orders/{order_id}", response_model=OrderOut)
async def get_order(order_id: str, db: DbSession) -> OrderOut:
    order = await _get_order_or_404(db, order_id)
    customer = await db.get(Customer, order.customer_id)
    return await _order_out(db, order, customer.external_id) # type: ignore


@app.post("/orders/{order_id}/cancel", response_model=OrderOut)
async def cancel_order(order_id: str, db: DbSession) -> OrderOut:
    order = await _get_order_or_404(db, order_id)
    if order.status in _TERMINAL_ORDER_STATUSES:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Order {order_id!r} cannot be cancelled from status {order.status!r}"
        )
    order.status = "cancelled"
    order.cancelled_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(order)
    customer = await db.get(Customer, order.customer_id)
    return await _order_out(db, order, customer.external_id) # type: ignore
