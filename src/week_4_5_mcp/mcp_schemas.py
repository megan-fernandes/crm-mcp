from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel

Risk = Literal["low", "elevated", "blocked"]
OperationStatus = Literal[
    "awaiting_confirmation",
    "confirmed",
    "executing",
    "completed",
    "failed",
    "rolled_back",
    "expired",
    "rejected",
]


class Customer(BaseModel):
    id: UUID
    external_id: str
    source: str
    name: str
    email: str | None
    phone: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class Product(BaseModel):
    external_id: str
    source: str
    name: str
    unit_price: Decimal
    currency: str
    status: str


class OrderItem(BaseModel):
    product_external_id: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class Order(BaseModel):
    id: UUID
    external_id: str
    source: str
    customer_id: UUID
    customer_external_id: str
    status: str
    total_amount: Decimal
    currency: str
    created_at: datetime
    updated_at: datetime
    cancelled_at: datetime | None
    items: list[OrderItem] = []


class PaginationInfo(BaseModel):
    next_cursor: str | None
    has_more: bool


class CustomerSearchResult(BaseModel):
    items: list[Customer]
    pagination: PaginationInfo


class OrderSearchResult(BaseModel):
    items: list[Order]
    pagination: PaginationInfo


class CapabilityResult(BaseModel):
    source: str
    capabilities: dict[str, bool]


class ConnectorHealth(BaseModel):
    source: str
    rate_limit: int | None
    requests_remaining: int | None
    reset_at: datetime | None
    consecutive_failures: int
    last_error: str | None
    last_error_at: datetime | None


class RetryPolicyInfo(BaseModel):
    max_attempts: int
    base_delay_seconds: float
    max_delay_seconds: float
    jitter: bool
    retryable_statuses: list[int]
    non_retryable_statuses: list[int]


class RateLimitState(BaseModel):
    source: str
    rate_limit: int | None
    requests_remaining: int | None
    reset_at: datetime | None


class BlastRadiusResult(BaseModel):
    records_matched: int
    records_affected: int
    sources_affected: list[str]
    risk: Risk
    confirmation_required: bool
    blocked: bool


class OperationPreview(BaseModel):
    operation_id: UUID
    action: str
    dry_run: bool
    requires_confirmation: bool
    allowed: bool
    before: dict[str, Any]
    proposed_after: dict[str, Any]
    blast_radius: BlastRadiusResult
    expires_at: datetime | None
    reason_if_blocked: str | None = None


class OperationResult(BaseModel):
    operation_id: UUID
    status: OperationStatus
    before_state: dict[str, Any] | None
    after_state: dict[str, Any] | None
    completed_at: datetime | None


class AuditEvent(BaseModel):
    id: UUID
    operation_id: UUID | None
    actor: str
    tool_name: str
    action: str
    target_type: str | None
    target_id: UUID | None
    result: str
    created_at: datetime
    metadata: dict[str, Any] | None
