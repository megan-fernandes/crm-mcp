from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class RawCustomerPage:
    items: list[dict[str, Any]]
    next_cursor: str | None
    has_more: bool


@dataclass(frozen=True)
class RawOrderPage:
    items: list[dict[str, Any]]
    next_cursor: str | None
    has_more: bool


class CRMConnector(Protocol):
    """Talks to one upstream CRM's HTTP API (see week_4_5_mcp.api.*) -- never touches the
    database directly. The gateway's own customers/orders tables are a separate concern,
    used only to resolve the gateway's internal id to (source, external_id)."""

    source: str

    async def search_customers(self, *, query: str | None, status: str | None, cursor: str | None, page_size: int) -> RawCustomerPage: ...

    async def get_customer(self, *, external_id: str) -> dict[str, Any] | None: ...

    async def search_orders(
        self, *, customer_external_id: str | None, status: str | None, cursor: str | None, page_size: int
    ) -> RawOrderPage: ...

    async def get_order(self, *, external_id: str) -> dict[str, Any] | None: ...

    async def update_customer(self, *, external_id: str, changes: dict[str, Any]) -> dict[str, Any]: ...

    async def cancel_order(self, *, external_id: str) -> dict[str, Any]: ...

    async def set_order_status(self, *, external_id: str, status: str, cancelled_at: Any) -> dict[str, Any]: ...

    async def bulk_update_customer_status(self, *, current_status: str, new_status: str, limit: int | None) -> int: ...

    async def count_customers_by_status(self, *, status: str) -> int: ...
