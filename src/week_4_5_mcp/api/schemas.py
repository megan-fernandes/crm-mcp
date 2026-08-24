from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

CustomerStatus = Literal["active", "inactive", "archived"]
OrderStatus = Literal["pending", "confirmed", "processing", "shipped", "delivered", "cancelled"]


class CustomerOut(BaseModel):
    gateway_id: str
    id: str
    name: str
    email: str | None
    phone: str | None
    status: CustomerStatus
    created_at: datetime
    updated_at: datetime


class CustomerUpdate(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    status: CustomerStatus | None = None


class OrderItemOut(BaseModel):
    product_id: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class OrderOut(BaseModel):
    gateway_id: str
    id: str
    customer_gateway_id: str
    customer_id: str
    status: OrderStatus
    total_amount: Decimal
    currency: str
    created_at: datetime
    updated_at: datetime
    cancelled_at: datetime | None
    items: list[OrderItemOut]


class CustomerPage(BaseModel):
    items: list[CustomerOut]
    next_cursor: str | None


class OrderPage(BaseModel):
    items: list[OrderOut]
    next_cursor: str | None


class CustomerOffsetPage(BaseModel):
    items: list[CustomerOut]
    page: int
    limit: int
    total: int
    total_pages: int


class OrderOffsetPage(BaseModel):
    items: list[OrderOut]
    page: int
    limit: int
    total: int
    total_pages: int


class BulkStatusUpdateRequest(BaseModel):
    current_status: CustomerStatus
    new_status: CustomerStatus
    limit: int | None = None


class BulkStatusUpdateResult(BaseModel):
    updated: int


class CustomerCountResult(BaseModel):
    count: int


class OrderStatusUpdate(BaseModel):
    status: OrderStatus
