from typing import Any

from week_4_5_mcp.api.legacy_crm import app as legacy_app
from week_4_5_mcp.connectors import failures
from week_4_5_mcp.connectors.base import RawCustomerPage, RawOrderPage
from week_4_5_mcp.connectors.transport import ApiClient
from week_4_5_mcp.errors import CapabilityNotSupportedError

SOURCE = "legacy"

_api = ApiClient(SOURCE, legacy_app, base_url="http://legacy.internal")


def _to_raw_customer(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "_gateway_id": data["gateway_id"],
        "id": data["id"],
        "name": data["name"],
        "email": data["email"],
        "phone": data["phone"],
        "status": data["status"],
        "created_at": data["created_at"],
        "updated_at": data["updated_at"],
    }


def _to_raw_order(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "_gateway_id": data["gateway_id"],
        "id": data["id"],
        "_customer_gateway_id": data["customer_gateway_id"],
        "customer_id": data["customer_id"],
        "status": data["status"],
        "amount": data["total_amount"],
        "currency": data["currency"],
        "created_at": data["created_at"],
        "updated_at": data["updated_at"],
        "cancelled_at": data["cancelled_at"],
        "line_items": [
            {"product_id": item["product_id"], "qty": item["quantity"], "price": item["unit_price"], "total": item["line_total"]}
            for item in data["items"]
        ],
    }


def _page_from_cursor(cursor: str | None) -> int:
    """Legacy speaks in page numbers. `cursor` (from the common connector Protocol) carries
    the page number as a string so the Protocol stays uniform across pagination styles."""
    return int(cursor) if cursor is not None else 1


class LegacyConnector:
    source = SOURCE

    async def search_customers(self, *, query: str | None, status: str | None, cursor: str | None, page_size: int) -> RawCustomerPage:
        failures.maybe_raise(SOURCE)
        page = _page_from_cursor(cursor)
        params: dict[str, Any] = {"page": page, "limit": page_size}
        if query is not None:
            params["query"] = query
        if status is not None:
            params["status"] = status
        data = await _api.request_json("GET", "/clients", params=params)
        has_more = data["page"] < data["total_pages"]
        return RawCustomerPage(
            items=[_to_raw_customer(c) for c in data["items"]],
            next_cursor=str(page + 1) if has_more else None,
            has_more=has_more,
        )

    async def get_customer(self, *, external_id: str) -> dict[str, Any] | None:
        failures.maybe_raise(SOURCE)
        data = await _api.get_or_none(f"/clients/{external_id}")
        return _to_raw_customer(data) if data is not None else None

    async def search_orders(
        self, *, customer_external_id: str | None, status: str | None, cursor: str | None, page_size: int
    ) -> RawOrderPage:
        failures.maybe_raise(SOURCE)
        page = _page_from_cursor(cursor)
        params: dict[str, Any] = {"page": page, "limit": page_size}
        if customer_external_id is not None:
            params["customer_id"] = customer_external_id
        if status is not None:
            params["status"] = status
        data = await _api.request_json("GET", "/orders", params=params)
        has_more = data["page"] < data["total_pages"]
        return RawOrderPage(
            items=[_to_raw_order(o) for o in data["items"]],
            next_cursor=str(page + 1) if has_more else None,
            has_more=has_more,
        )

    async def get_order(self, *, external_id: str) -> dict[str, Any] | None:
        failures.maybe_raise(SOURCE)
        data = await _api.get_or_none(f"/orders/{external_id}")
        return _to_raw_order(data) if data is not None else None

    async def update_customer(self, *, external_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        failures.maybe_raise(SOURCE)
        data = await _api.request_json("PATCH", f"/clients/{external_id}", json=changes)
        return _to_raw_customer(data)

    async def cancel_order(self, *, external_id: str) -> dict[str, Any]:
        # Defense in depth: the capability layer must reject this before the connector is ever called.
        raise CapabilityNotSupportedError(f"{SOURCE!r} connector does not support order.cancel")

    async def set_order_status(self, *, external_id: str, status: str, cancelled_at: Any) -> dict[str, Any]:
        failures.maybe_raise(SOURCE)
        data = await _api.request_json("POST", f"/orders/{external_id}/status", json={"status": status})
        return _to_raw_order(data)

    async def bulk_update_customer_status(self, *, current_status: str, new_status: str, limit: int | None) -> int:
        failures.maybe_raise(SOURCE)
        payload = {"current_status": current_status, "new_status": new_status, "limit": limit}
        data = await _api.request_json("POST", "/clients/bulk-status", json=payload)
        return data["updated"]

    async def count_customers_by_status(self, *, status: str) -> int:
        failures.maybe_raise(SOURCE)
        data = await _api.request_json("GET", "/clients/count", params={"status": status})
        return data["count"]
