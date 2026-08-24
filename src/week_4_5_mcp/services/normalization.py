from typing import Any

from week_4_5_mcp.mcp_schemas import Customer, Order, OrderItem


def normalize_customer(raw: dict[str, Any], source: str) -> Customer:
    if source == "acme":
        return Customer(
            id=raw["_gatewayId"],
            external_id=raw["customerId"],
            source=source,
            name=raw["fullName"],
            email=raw["emailAddress"],
            phone=raw["phone"],
            status=raw["status"],
            created_at=raw["createdAt"],
            updated_at=raw["updatedAt"],
        )
    if source == "legacy":
        return Customer(
            id=raw["_gateway_id"],
            external_id=raw["id"],
            source=source,
            name=raw["name"],
            email=raw["email"],
            phone=raw["phone"],
            status=raw["status"],
            created_at=raw["created_at"],
            updated_at=raw["updated_at"],
        )
    raise ValueError(f"Unknown source: {source!r}")


def normalize_order(raw: dict[str, Any], source: str) -> Order:
    if source == "acme":
        items = [
            OrderItem(product_external_id=i["productId"], quantity=i["quantity"], unit_price=i["unitPrice"], line_total=i["lineTotal"])
            for i in raw["items"]
        ]
        return Order(
            id=raw["_gatewayId"],
            external_id=raw["orderId"],
            source=source,
            customer_id=raw["_customerGatewayId"],
            customer_external_id=raw["customerId"],
            status=raw["status"],
            total_amount=raw["totalAmount"],
            currency=raw["currency"],
            created_at=raw["createdAt"],
            updated_at=raw["updatedAt"],
            cancelled_at=raw["cancelledAt"],
            items=items,
        )
    if source == "legacy":
        items = [
            OrderItem(product_external_id=i["product_id"], quantity=i["qty"], unit_price=i["price"], line_total=i["total"])
            for i in raw["line_items"]
        ]
        return Order(
            id=raw["_gateway_id"],
            external_id=raw["id"],
            source=source,
            customer_id=raw["_customer_gateway_id"],
            customer_external_id=raw["customer_id"],
            status=raw["status"],
            total_amount=raw["amount"],
            currency=raw["currency"],
            created_at=raw["created_at"],
            updated_at=raw["updated_at"],
            cancelled_at=raw["cancelled_at"],
            items=items,
        )
    raise ValueError(f"Unknown source: {source!r}")
