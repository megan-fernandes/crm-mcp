from typing import Any

from week_4_5_mcp.api.acme_crm import app as acme_app
from week_4_5_mcp.connectors import failures
from week_4_5_mcp.connectors.base import RawCustomerPage, RawOrderPage
from week_4_5_mcp.connectors.transport import ApiClient

SOURCE = "acme"

_api = ApiClient(SOURCE, acme_app, base_url="http://acme.internal")


def _to_raw_customer(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "_gatewayId": data["gateway_id"],
        "customerId": data["id"],
        "fullName": data["name"],
        "emailAddress": data["email"],
        "phone": data["phone"],
        "status": data["status"],
        "createdAt": data["created_at"],
        "updatedAt": data["updated_at"],
    }


def _to_raw_order(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "_gatewayId": data["gateway_id"],
        "orderId": data["id"],
        "_customerGatewayId": data["customer_gateway_id"],
        "customerId": data["customer_id"],
        "status": data["status"],
        "totalAmount": data["total_amount"],
        "currency": data["currency"],
        "createdAt": data["created_at"],
        "updatedAt": data["updated_at"],
        "cancelledAt": data["cancelled_at"],
        "items": [
            {
                "productId": item["product_id"],
                "quantity": item["quantity"],
                "unitPrice": item["unit_price"],
                "lineTotal": item["line_total"],
            }
            for item in data["items"]
        ],
    }


class AcmeConnector:
    source = SOURCE

    async def search_customers(self, *, query: str | None, status: str | None, cursor: str | None, page_size: int) -> RawCustomerPage:
        failures.maybe_raise(SOURCE)
        params: dict[str, Any] = {"limit": page_size}
        if cursor is not None:
            params["cursor"] = cursor
        if query is not None:
            params["query"] = query
        if status is not None:
            params["status"] = status
        data = await _api.request_json("GET", "/customers", params=params)
        return RawCustomerPage(
            items=[_to_raw_customer(c) for c in data["items"]], next_cursor=data["next_cursor"], has_more=data["next_cursor"] is not None
        )

    async def get_customer(self, *, external_id: str) -> dict[str, Any] | None:
        failures.maybe_raise(SOURCE)
        data = await _api.get_or_none(f"/customers/{external_id}")
        return _to_raw_customer(data) if data is not None else None

    async def search_orders(
        self, *, customer_external_id: str | None, status: str | None, cursor: str | None, page_size: int
    ) -> RawOrderPage:
        failures.maybe_raise(SOURCE)
        params: dict[str, Any] = {"limit": page_size}
        if cursor is not None:
            params["cursor"] = cursor
        if customer_external_id is not None:
            params["customer_id"] = customer_external_id
        if status is not None:
            params["status"] = status
        data = await _api.request_json("GET", "/orders", params=params)
        return RawOrderPage(
            items=[_to_raw_order(o) for o in data["items"]], next_cursor=data["next_cursor"], has_more=data["next_cursor"] is not None
        )

    async def get_order(self, *, external_id: str) -> dict[str, Any] | None:
        failures.maybe_raise(SOURCE)
        data = await _api.get_or_none(f"/orders/{external_id}")
        return _to_raw_order(data) if data is not None else None

    async def update_customer(self, *, external_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        failures.maybe_raise(SOURCE)
        data = await _api.request_json("PATCH", f"/customers/{external_id}", json=changes)
        return _to_raw_customer(data)

    async def cancel_order(self, *, external_id: str) -> dict[str, Any]:
        failures.maybe_raise(SOURCE)
        data = await _api.request_json("POST", f"/orders/{external_id}/cancel")
        return _to_raw_order(data)

    async def set_order_status(self, *, external_id: str, status: str, cancelled_at: Any) -> dict[str, Any]:
        failures.maybe_raise(SOURCE)
        data = await _api.request_json("POST", f"/orders/{external_id}/status", json={"status": status})
        return _to_raw_order(data)

    async def bulk_update_customer_status(self, *, current_status: str, new_status: str, limit: int | None) -> int:
        failures.maybe_raise(SOURCE)
        payload = {"current_status": current_status, "new_status": new_status, "limit": limit}
        data = await _api.request_json("POST", "/customers/bulk-status", json=payload)
        return data["updated"]

    async def count_customers_by_status(self, *, status: str) -> int:
        failures.maybe_raise(SOURCE)
        data = await _api.request_json("GET", "/customers/count", params={"status": status})
        return data["count"]
