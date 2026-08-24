from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.api.pagination import decode_cursor, encode_cursor
from week_4_5_mcp.api.schemas import (
    BulkStatusUpdateRequest,
    BulkStatusUpdateResult,
    CustomerCountResult,
    CustomerOut,
    CustomerPage,
    CustomerUpdate,
    OrderItemOut,
    OrderOut,
    OrderPage,
    OrderStatusUpdate,
)
from week_4_5_mcp.db.models import Customer, Order, OrderItem, Product
from week_4_5_mcp.db.session import get_session

# Path/body ids are Acme's own external_id, not the gateway's internal UUID --
# a real upstream CRM has no concept of our internal id. `gateway_id` is included
# purely so the gateway's connector layer can carry its own identity through.
SOURCE = "acme"
_TERMINAL_ORDER_STATUSES = {"delivered", "cancelled"}
DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 200

app = FastAPI(title="Acme CRM")

DbSession = Annotated[AsyncSession, Depends(get_session)]
Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)]


def _customer_out(customer: Customer) -> CustomerOut:
    return CustomerOut(
        gateway_id=str(customer.id),
        id=customer.external_id,
        name=customer.name,
        email=customer.email,
        phone=customer.phone,
        status=customer.status,  # type: ignore
        created_at=customer.created_at,
        updated_at=customer.updated_at,
    )


async def _get_customer_or_404(db: AsyncSession, customer_id: str) -> Customer:
    customer = await db.scalar(select(Customer).where(Customer.source == SOURCE, Customer.external_id == customer_id))
    if customer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Customer {customer_id!r} not found")
    return customer


async def _get_order_or_404(db: AsyncSession, order_id: str) -> Order:
    order = await db.scalar(select(Order).where(Order.source == SOURCE, Order.external_id == order_id))
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Order {order_id!r} not found")
    return order


async def _order_out(db: AsyncSession, order: Order, customer: Customer) -> OrderOut:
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
        gateway_id=str(order.id),
        id=order.external_id,
        customer_gateway_id=str(customer.id),
        customer_id=customer.external_id,
        status=order.status,  # type: ignore
        total_amount=order.total_amount,
        currency=order.currency,
        created_at=order.created_at,
        updated_at=order.updated_at,
        cancelled_at=order.cancelled_at,
        items=items,
    )


@app.get("/customers", response_model=CustomerPage)
async def list_customers(
    db: DbSession,
    limit: Limit = DEFAULT_PAGE_LIMIT,
    cursor: str | None = None,
    query: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
) -> CustomerPage:
    stmt = select(Customer).where(Customer.source == SOURCE)
    if status_filter is not None:
        stmt = stmt.where(Customer.status == status_filter)
    if query is not None:
        stmt = stmt.where(Customer.name.ilike(f"%{query}%"))
    if cursor is not None:
        stmt = stmt.where(Customer.external_id > decode_cursor(cursor))
    stmt = stmt.order_by(Customer.external_id).limit(limit + 1)

    rows = list(await db.scalars(stmt))
    page, has_more = rows[:limit], len(rows) > limit
    next_cursor = encode_cursor(page[-1].external_id) if has_more else None
    return CustomerPage(items=[_customer_out(customer) for customer in page], next_cursor=next_cursor)


@app.get("/customers/count", response_model=CustomerCountResult)
async def count_customers(db: DbSession, status_filter: str = Query(alias="status")) -> CustomerCountResult:
    count = await db.scalar(select(func.count()).select_from(Customer).where(Customer.source == SOURCE, Customer.status == status_filter))
    return CustomerCountResult(count=count or 0)


@app.post("/customers/bulk-status", response_model=BulkStatusUpdateResult)
async def bulk_update_customer_status(payload: BulkStatusUpdateRequest, db: DbSession) -> BulkStatusUpdateResult:
    stmt = select(Customer).where(Customer.source == SOURCE, Customer.status == payload.current_status)
    if payload.limit is not None:
        stmt = stmt.limit(payload.limit)
    rows = list(await db.scalars(stmt))
    for customer in rows:
        customer.status = payload.new_status
    await db.commit()
    return BulkStatusUpdateResult(updated=len(rows))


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
async def list_orders(
    db: DbSession,
    limit: Limit = DEFAULT_PAGE_LIMIT,
    cursor: str | None = None,
    customer_id: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
) -> OrderPage:
    stmt = select(Order).where(Order.source == SOURCE)
    if status_filter is not None:
        stmt = stmt.where(Order.status == status_filter)
    if customer_id is not None:
        owner_id = await db.scalar(select(Customer.id).where(Customer.source == SOURCE, Customer.external_id == customer_id))
        stmt = stmt.where(Order.customer_id == owner_id)
    if cursor is not None:
        stmt = stmt.where(Order.external_id > decode_cursor(cursor))
    stmt = stmt.order_by(Order.external_id).limit(limit + 1)

    rows = list(await db.scalars(stmt))
    page, has_more = rows[:limit], len(rows) > limit
    next_cursor = encode_cursor(page[-1].external_id) if has_more else None

    customers_by_id = {
        customer.id: customer
        for customer in await db.scalars(select(Customer).where(Customer.id.in_({order.customer_id for order in page})))
    } if page else {}
    items = [await _order_out(db, order, customers_by_id[order.customer_id]) for order in page]
    return OrderPage(items=items, next_cursor=next_cursor)


@app.get("/orders/{order_id}", response_model=OrderOut)
async def get_order(order_id: str, db: DbSession) -> OrderOut:
    order = await _get_order_or_404(db, order_id)
    customer = await db.get(Customer, order.customer_id)
    return await _order_out(db, order, customer)  # type: ignore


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
    return await _order_out(db, order, customer)  # type: ignore


@app.post("/orders/{order_id}/status", response_model=OrderOut)
async def set_order_status(order_id: str, payload: OrderStatusUpdate, db: DbSession) -> OrderOut:
    """Generic status setter -- used by the gateway's connector layer to restore a prior
    state (e.g. rollback of a cancellation). Not part of the ordinary customer-facing flow."""
    order = await _get_order_or_404(db, order_id)
    order.status = payload.status
    order.cancelled_at = datetime.now(timezone.utc) if payload.status == "cancelled" else None
    await db.commit()
    await db.refresh(order)
    customer = await db.get(Customer, order.customer_id)
    return await _order_out(db, order, customer)  # type: ignore
