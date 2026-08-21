import math
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.api.schemas import CustomerOffsetPage, CustomerOut, CustomerUpdate
from week_4_5_mcp.db.models import Customer
from week_4_5_mcp.db.session import get_session

# Path/body ids are legacy's own external_id, not the gateway's internal UUID --
# a real upstream CRM has no concept of our internal id.
SOURCE = "legacy"
DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 200

app = FastAPI(title="Legacy CRM")

DbSession = Annotated[AsyncSession, Depends(get_session)]
Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)]
Page = Annotated[int, Query(ge=1)]


def _client_out(customer: Customer) -> CustomerOut:
    return CustomerOut(
        id=customer.external_id,
        name=customer.name,
        email=customer.email,
        phone=customer.phone,
        status=customer.status, # type: ignore
        created_at=customer.created_at,
        updated_at=customer.updated_at,
    )


async def _get_client_or_404(db: AsyncSession, client_id: str) -> Customer:
    customer = await db.scalar(select(Customer).where(Customer.source == SOURCE, Customer.external_id == client_id))
    if customer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Client {client_id!r} not found")
    return customer


@app.get("/clients", response_model=CustomerOffsetPage)
async def list_customers(db: DbSession, page: Page = 1, limit: Limit = DEFAULT_PAGE_LIMIT) -> CustomerOffsetPage:
    print(f"Listing customers with page={page}, limit={limit}")
    total = await db.scalar(select(func.count()).select_from(Customer).where(Customer.source == SOURCE))
    rows = await db.scalars(
        select(Customer)
        .where(Customer.source == SOURCE)
        .order_by(Customer.external_id)
        .offset((page - 1) * limit)
        .limit(limit)
    )
    total_pages = math.ceil(total / limit) if total else 0
    return CustomerOffsetPage(
        items=[_client_out(customer) for customer in rows],
        page=page,
        limit=limit,
        total=total, # type: ignore 
        total_pages=total_pages,
    )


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