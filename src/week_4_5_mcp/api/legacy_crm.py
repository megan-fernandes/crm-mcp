import math
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.api.schemas import (
    BulkStatusUpdateRequest,
    BulkStatusUpdateResult,
    CustomerCountResult,
    CustomerOffsetPage,
    CustomerOut,
    CustomerUpdate,
    OrderItemOut,
    OrderOffsetPage,
    OrderOut,
    OrderStatusUpdate,
)
from week_4_5_mcp.db.models import Customer, Order, OrderItem, Product
from week_4_5_mcp.db.session import get_session

# Path/body ids are legacy's own external_id, not the gateway's internal UUID --
# a real upstream CRM has no concept of our internal id. `gateway_id` is included
# purely so the gateway's connector layer can carry its own identity through.
SOURCE = "legacy"
_TERMINAL_ORDER_STATUSES = {"delivered", "cancelled"}
DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 200

app = FastAPI(title="Legacy CRM")

DbSession = Annotated[AsyncSession, Depends(get_session)]
Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)]
Page = Annotated[int, Query(ge=1)]


def _client_out(customer: Customer) -> CustomerOut:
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


async def _get_client_or_404(db: AsyncSession, client_id: str) -> Customer:
    customer = await db.scalar(select(Customer).where(Customer.source == SOURCE, Customer.external_id == client_id))
    if customer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Client {client_id!r} not found")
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


@app.get("/clients", response_model=CustomerOffsetPage)
async def list_customers(
    db: DbSession,
    page: Page = 1,
    limit: Limit = DEFAULT_PAGE_LIMIT,
    query: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
) -> CustomerOffsetPage:
    stmt = select(Customer).where(Customer.source == SOURCE)
    if status_filter is not None:
        stmt = stmt.where(Customer.status == status_filter)
    if query is not None:
        stmt = stmt.where(Customer.name.ilike(f"%{query}%"))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = await db.scalar(count_stmt)
    rows = await db.scalars(stmt.order_by(Customer.external_id).offset((page - 1) * limit).limit(limit))
    total_pages = math.ceil(total / limit) if total else 0
    return CustomerOffsetPage(
        items=[_client_out(customer) for customer in rows],
        page=page,
        limit=limit,
        total=total or 0,
        total_pages=total_pages,
    )


@app.get("/clients/count", response_model=CustomerCountResult)
async def count_clients(db: DbSession, status_filter: str = Query(alias="status")) -> CustomerCountResult:
    count = await db.scalar(select(func.count()).select_from(Customer).where(Customer.source == SOURCE, Customer.status == status_filter))
    return CustomerCountResult(count=count or 0)


@app.post("/clients/bulk-status", response_model=BulkStatusUpdateResult)
async def bulk_update_client_status(payload: BulkStatusUpdateRequest, db: DbSession) -> BulkStatusUpdateResult:
    stmt = select(Customer).where(Customer.source == SOURCE, Customer.status == payload.current_status)
    if payload.limit is not None:
        stmt = stmt.limit(payload.limit)
    rows = list(await db.scalars(stmt))
    for customer in rows:
        customer.status = payload.new_status
    await db.commit()
    return BulkStatusUpdateResult(updated=len(rows))


@app.get("/clients/{client_id}", response_model=CustomerOut)
async def get_client(client_id: str, db: DbSession) -> CustomerOut:
    return _client_out(await _get_client_or_404(db, client_id))


@app.patch("/clients/{client_id}", response_model=CustomerOut)
async def update_client(client_id: str, payload: CustomerUpdate, db: DbSession) -> CustomerOut:
    customer = await _get_client_or_404(db, client_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(customer, field, value)
    await db.commit()
    await db.refresh(customer)
    return _client_out(customer)


@app.get("/orders", response_model=OrderOffsetPage)
async def list_orders(
    db: DbSession,
    page: Page = 1,
    limit: Limit = DEFAULT_PAGE_LIMIT,
    customer_id: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
) -> OrderOffsetPage:
    stmt = select(Order).where(Order.source == SOURCE)
    if status_filter is not None:
        stmt = stmt.where(Order.status == status_filter)
    if customer_id is not None:
        owner_id = await db.scalar(select(Customer.id).where(Customer.source == SOURCE, Customer.external_id == customer_id))
        stmt = stmt.where(Order.customer_id == owner_id)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = await db.scalar(count_stmt)
    rows = list(await db.scalars(stmt.order_by(Order.external_id).offset((page - 1) * limit).limit(limit)))
    total_pages = math.ceil(total / limit) if total else 0

    customers_by_id = {
        customer.id: customer
        for customer in await db.scalars(select(Customer).where(Customer.id.in_({order.customer_id for order in rows})))
    } if rows else {}
    items = [await _order_out(db, order, customers_by_id[order.customer_id]) for order in rows]
    return OrderOffsetPage(items=items, page=page, limit=limit, total=total or 0, total_pages=total_pages)


@app.get("/orders/{order_id}", response_model=OrderOut)
async def get_order(order_id: str, db: DbSession) -> OrderOut:
    order = await _get_order_or_404(db, order_id)
    customer = await db.get(Customer, order.customer_id)
    return await _order_out(db, order, customer)  # type: ignore


@app.post("/orders/{order_id}/cancel", response_model=OrderOut)
async def cancel_order(order_id: str) -> OrderOut:
    # Legacy never supports order.cancel -- reject before touching any state.
    raise HTTPException(status.HTTP_403_FORBIDDEN, f"{SOURCE!r} does not support order cancellation")


@app.post("/orders/{order_id}/status", response_model=OrderOut)
async def set_order_status(order_id: str, payload: OrderStatusUpdate, db: DbSession) -> OrderOut:
    """Generic status setter for structural symmetry with Acme -- never actually reachable via a
    real workflow since legacy has no cancel capability to roll back in the first place."""
    order = await _get_order_or_404(db, order_id)
    order.status = payload.status
    order.cancelled_at = datetime.now(timezone.utc) if payload.status == "cancelled" else None
    await db.commit()
    await db.refresh(order)
    customer = await db.get(Customer, order.customer_id)
    return await _order_out(db, order, customer)  # type: ignore
