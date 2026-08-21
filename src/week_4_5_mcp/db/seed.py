import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from week_4_5_mcp.config import get_settings
from week_4_5_mcp.db.models import (
    AuditLog,
    Capability,
    ConnectorState,
    Customer,
    IdempotencyKey,
    Operation,
    Order,
    OrderItem,
    Product,
)
from week_4_5_mcp.db.seed_helpers import deterministic_hash, deterministic_uuid
from week_4_5_mcp.db.session import get_sessionmaker

_NOW = datetime.now(timezone.utc)


async def _upsert_ignore(session: AsyncSession, model: type, rows: list[dict[str, Any]], conflict_columns: list[str]) -> None:
    if not rows:
        return
    stmt = pg_insert(model).values(rows).on_conflict_do_nothing(index_elements=conflict_columns)
    await session.execute(stmt)


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------

# (external_id, name, status, email, phone)
_ACME_CUSTOMERS = [
    ("ACME-CUST-0001", "Priya Natarajan", "active", "priya.natarajan@example.com", "+1-555-0101"),
    ("ACME-CUST-0002", "Jordan Whitfield", "active", "jordan.whitfield@example.com", "+1-555-0102"),
    ("ACME-CUST-0003", "Elena Marsh", "active", "elena.marsh@example.com", "+1-555-0103"),
    ("ACME-CUST-0004", "Tobias Reyes", "active", "tobias.reyes@example.com", "+1-555-0104"),
    ("ACME-CUST-0005", "Aiko Tanaka", "active", "aiko.tanaka@example.com", "+1-555-0105"),
    ("ACME-CUST-0006", "Marcus Delgado", "active", "marcus.delgado@example.com", "+1-555-0106"),
    ("ACME-CUST-0007", "Fiona Callahan", "active", "fiona.callahan@example.com", "+1-555-0107"),
    ("ACME-CUST-0008", "Kwame Boateng", "active", "kwame.boateng@example.com", "+1-555-0108"),
    ("ACME-CUST-0009", "Selin Aydin", "active", "selin.aydin@example.com", "+1-555-0109"),
    ("ACME-CUST-0010", "Owen Fitzgerald", "active", "owen.fitzgerald@example.com", "+1-555-0110"),
    ("ACME-CUST-0011", "Renee Vasquez", "inactive", "renee.vasquez@example.com", "+1-555-0111"),
    ("ACME-CUST-0012", "Dmitri Orlov", "inactive", "dmitri.orlov@example.com", "+1-555-0112"),
    ("ACME-CUST-0013", "Noor Haddad", "inactive", "noor.haddad@example.com", "+1-555-0113"),
    ("ACME-CUST-0014", "Casey Lindqvist", "active", "casey.lindqvist.a@example.com", "+1-555-0114"),
    ("ACME-CUST-0015", "Casey Lindqvist", "active", "casey.lindqvist.b@example.com", "+1-555-0115"),
    ("ACME-CUST-0016", "Harriet Okafor", "active", "harriet.okafor@example.com", None),
    ("ACME-CUST-0017", "Lucas Bergmann", "active", None, "+1-555-0117"),
    ("ACME-CUST-0018", "Simone Vitale", "active", "shared.customer@example.com", "+1-555-0118"),
]

_LEGACY_CUSTOMERS = [
    ("LGY-1001", "Wendy Sokolov", "active", "wendy.sokolov@example.com", "+1-555-0201"),
    ("LGY-1002", "Anders Lindgren", "active", "anders.lindgren@example.com", "+1-555-0202"),
    ("LGY-1003", "Mei Chen", "active", "mei.chen@example.com", "+1-555-0203"),
    ("LGY-1004", "Diego Salazar", "active", "diego.salazar@example.com", "+1-555-0204"),
    ("LGY-1005", "Ingrid Halvorsen", "active", "ingrid.halvorsen@example.com", "+1-555-0205"),
    ("LGY-1006", "Femi Adeyemi", "active", "femi.adeyemi@example.com", "+1-555-0206"),
    ("LGY-1007", "Rosalind Pemberton", "active", "rosalind.pemberton@example.com", "+1-555-0207"),
    ("LGY-1008", "Hassan Malik", "active", "hassan.malik@example.com", "+1-555-0208"),
    ("LGY-1009", "Yulia Petrova", "active", "yulia.petrova@example.com", "+1-555-0209"),
    ("LGY-1010", "Connor McAllister", "active", "connor.mcallister@example.com", "+1-555-0210"),
    ("LGY-1011", "Beatrice Nguyen", "inactive", "beatrice.nguyen@example.com", "+1-555-0211"),
    ("LGY-1012", "Salvador Rios", "inactive", "salvador.rios@example.com", "+1-555-0212"),
    ("LGY-1013", "Astrid Johansson", "inactive", "astrid.johansson@example.com", "+1-555-0213"),
    ("LGY-1014", "Percival Hume", "active", "percival.hume@example.com", "+1-555-0214"),
    ("LGY-1015", "Zara Ahmadi", "active", "zara.ahmadi@example.com", "+1-555-0215"),
    ("LGY-1016", "Otto Brandt", "active", "otto.brandt@example.com", None),
    ("LGY-1017", "Ines Duarte", "active", None, "+1-555-0217"),
    ("LGY-1018", "Miriam Aslan", "active", "shared.customer@example.com", "+1-555-0218"),
]


def _customer_row(source: str, external_id: str, name: str, status: str, email: str | None, phone: str | None) -> dict[str, Any]:
    return {
        "id": deterministic_uuid("customer", f"{source}:{external_id}"),
        "external_id": external_id,
        "source": source,
        "name": name,
        "email": email,
        "phone": phone,
        "status": status,
    }


async def seed_customers(session: AsyncSession) -> dict[str, Any]:
    rows = [_customer_row("acme", *c) for c in _ACME_CUSTOMERS] + [_customer_row("legacy", *c) for c in _LEGACY_CUSTOMERS]
    await _upsert_ignore(session, Customer, rows, ["source", "external_id"])
    return {row["external_id"]: row["id"] for row in rows}


async def seed_bulk_inactive_customers(session: AsyncSession, count: int) -> None:
    rows = [
        _customer_row(
            "acme",
            f"ACME-BULK-{i:04d}",
            f"Bulk Inactive Customer {i}",
            "inactive",
            None,
            None,
        )
        for i in range(1, count + 1)
    ]
    await _upsert_ignore(session, Customer, rows, ["source", "external_id"])


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------

# (source, external_id, key, name, description, unit_price, currency, status)
_PRODUCTS = [
    ("acme", "ACME-PRD-001", "laptop_stand", "Aerolift Laptop Stand", "Adjustable aluminum laptop stand.", Decimal("39.99"), "USD", "active"),
    ("acme", "ACME-PRD-002", "mech_keyboard", "Keystone Mechanical Keyboard", "Tactile mechanical keyboard, tenkeyless.", Decimal("89.99"), "USD", "active"),
    ("acme", "ACME-PRD-003", "usb_hub", "Nexlink USB-C Hub", "7-in-1 USB-C hub.", Decimal("24.99"), "USD", "inactive"),
    ("acme", "ACME-PRD-004", "monitor", "Clearview 27in Monitor", "27-inch QHD monitor.", Decimal("259.99"), "USD", "active"),
    ("acme", "ACME-PRD-005", "office_chair", "Meridian Office Chair", "Ergonomic mesh-back office chair.", Decimal("349.99"), "USD", "active"),
    ("legacy", "LGY-PRD-101", "wireless_mouse", "Glidepoint Wireless Mouse", "Ergonomic wireless mouse.", Decimal("19.99"), "USD", "active"),
    ("legacy", "LGY-PRD-102", "headset", "Auralite Headset", "Noise-isolating over-ear headset.", Decimal("59.99"), "USD", "active"),
    ("legacy", "LGY-PRD-103", "webcam", "Focalpoint Webcam", "1080p USB webcam.", Decimal("45.99"), "USD", "inactive"),
    ("legacy", "LGY-PRD-104", "docking_station", "Junction Docking Station", "Dual-monitor USB-C docking station.", Decimal("189.99"), "USD", "active"),
    ("legacy", "LGY-PRD-105", "external_ssd", "Vaultdrive External SSD 1TB", "1TB portable NVMe SSD.", Decimal("129.99"), "USD", "active"),
]


async def seed_products(session: AsyncSession) -> dict[str, tuple[Any, Decimal]]:
    rows = []
    catalog: dict[str, tuple[Any, Decimal]] = {}
    for source, external_id, key, name, description, unit_price, currency, status in _PRODUCTS:
        product_id = deterministic_uuid("product", f"{source}:{external_id}")
        rows.append(
            {
                "id": product_id,
                "external_id": external_id,
                "source": source,
                "name": name,
                "description": description,
                "unit_price": unit_price,
                "currency": currency,
                "status": status,
            }
        )
        catalog[key] = (product_id, unit_price)
    await _upsert_ignore(session, Product, rows, ["source", "external_id"])
    return catalog


# ---------------------------------------------------------------------------
# Orders + order items
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OrderSpec:
    key: str
    source: str
    customer_key: str
    status: str
    items: list[tuple[str, int]]
    cancelled: bool = False


_ORDER_SPECS = [
    OrderSpec("A1", "acme", "ACME-CUST-0001", "pending", [("laptop_stand", 1)]),
    OrderSpec("A2", "acme", "ACME-CUST-0001", "confirmed", [("mech_keyboard", 1)]),
    OrderSpec("A3", "acme", "ACME-CUST-0002", "processing", [("laptop_stand", 2), ("mech_keyboard", 1)]),
    OrderSpec("A4", "acme", "ACME-CUST-0003", "shipped", [("office_chair", 3), ("monitor", 2)]),
    OrderSpec("A5", "acme", "ACME-CUST-0004", "delivered", [("monitor", 1)]),
    OrderSpec("A6", "acme", "ACME-CUST-0004", "delivered", [("office_chair", 4)]),
    OrderSpec("A7", "acme", "ACME-CUST-0005", "cancelled", [("laptop_stand", 1)], cancelled=True),
    OrderSpec("A8", "acme", "ACME-CUST-0006", "cancelled", [("mech_keyboard", 2)], cancelled=True),
    OrderSpec("A9", "acme", "ACME-CUST-0007", "cancelled", [("monitor", 1)], cancelled=True),
    OrderSpec("A10", "acme", "ACME-CUST-0008", "pending", [("laptop_stand", 3)]),
    OrderSpec("A11", "acme", "ACME-CUST-0009", "confirmed", [("mech_keyboard", 1), ("laptop_stand", 1)]),
    OrderSpec("A12", "acme", "ACME-CUST-0010", "processing", [("monitor", 1)]),
    OrderSpec("L1", "legacy", "LGY-1001", "pending", [("wireless_mouse", 2)]),
    OrderSpec("L2", "legacy", "LGY-1001", "shipped", [("docking_station", 4), ("external_ssd", 3)]),
    OrderSpec("L3", "legacy", "LGY-1002", "confirmed", [("headset", 1)]),
    OrderSpec("L4", "legacy", "LGY-1003", "processing", [("wireless_mouse", 1), ("headset", 1)]),
    OrderSpec("L5", "legacy", "LGY-1004", "delivered", [("external_ssd", 2)]),
    OrderSpec("L6", "legacy", "LGY-1005", "delivered", [("docking_station", 1)]),
    OrderSpec("L7", "legacy", "LGY-1006", "cancelled", [("headset", 2)], cancelled=True),
    OrderSpec("L8", "legacy", "LGY-1007", "pending", [("wireless_mouse", 3)]),
    OrderSpec("L9", "legacy", "LGY-1008", "confirmed", [("external_ssd", 1)]),
    OrderSpec("L10", "legacy", "LGY-1009", "shipped", [("docking_station", 6)]),
    OrderSpec("L11", "legacy", "LGY-1010", "processing", [("headset", 1), ("wireless_mouse", 2)]),
    OrderSpec("L12", "legacy", "LGY-1002", "pending", [("external_ssd", 1)]),
    OrderSpec("L13", "legacy", "LGY-1003", "cancelled", [("wireless_mouse", 1)], cancelled=True),
    OrderSpec("L14", "legacy", "LGY-1001", "delivered", [("docking_station", 6)]),
    OrderSpec("L15", "legacy", "LGY-1004", "confirmed", [("headset", 1)]),
    OrderSpec("L16", "legacy", "LGY-1005", "pending", [("wireless_mouse", 1)]),
    OrderSpec("L17", "legacy", "LGY-1006", "processing", [("external_ssd", 1), ("wireless_mouse", 1)]),
    OrderSpec("L18", "legacy", "LGY-1007", "shipped", [("headset", 2)]),
]


async def seed_orders_and_items(
    session: AsyncSession, customer_ids: dict[str, Any], product_catalog: dict[str, tuple[Any, Decimal]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    order_rows = []
    item_rows = []
    for index, spec in enumerate(_ORDER_SPECS, start=1):
        external_id = f"{spec.source.upper()}-ORD-{index:04d}"
        order_id = deterministic_uuid("order", f"{spec.source}:{external_id}")
        customer_id = customer_ids[spec.customer_key]

        total_amount = Decimal("0.00")
        for product_key, quantity in spec.items:
            product_id, unit_price = product_catalog[product_key]
            item_line_total = (unit_price * quantity).quantize(Decimal("0.01"))
            total_amount += item_line_total
            item_rows.append(
                {
                    "id": deterministic_uuid("order_item", f"{spec.source}:{external_id}:{product_key}"),
                    "order_id": order_id,
                    "product_id": product_id,
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "line_total": item_line_total,
                }
            )

        order_rows.append(
            {
                "id": order_id,
                "external_id": external_id,
                "source": spec.source,
                "customer_id": customer_id,
                "status": spec.status,
                "total_amount": total_amount,
                "currency": "USD",
                "cancelled_at": _NOW - timedelta(days=1) if spec.cancelled else None,
            }
        )

    await _upsert_ignore(session, Order, order_rows, ["source", "external_id"])
    await _upsert_ignore(session, OrderItem, item_rows, ["id"])
    return order_rows, item_rows


# ---------------------------------------------------------------------------
# Capabilities + connector state
# ---------------------------------------------------------------------------

_CAPABILITY_MATRIX = [
    ("acme", "customer.read", True),
    ("acme", "customer.search", True),
    ("acme", "customer.write", True),
    ("acme", "order.read", True),
    ("acme", "order.create", True),
    ("acme", "order.cancel", True),
    ("legacy", "customer.read", True),
    ("legacy", "customer.search", True),
    ("legacy", "customer.write", True),
    ("legacy", "order.read", True),
    ("legacy", "order.create", True),
    ("legacy", "order.cancel", False),
]


async def seed_capabilities(session: AsyncSession) -> None:
    rows = [
        {
            "id": deterministic_uuid("capability", f"{source}:{capability}"),
            "source": source,
            "capability": capability,
            "enabled": enabled,
        }
        for source, capability, enabled in _CAPABILITY_MATRIX
    ]
    await _upsert_ignore(session, Capability, rows, ["source", "capability"])


async def seed_connector_state(session: AsyncSession) -> None:
    reset_at = _NOW + timedelta(minutes=1)
    rows = [
        {
            "source": "acme",
            "rate_limit": 100,
            "requests_remaining": 100,
            "reset_at": reset_at,
            "last_error": None,
            "last_error_at": None,
            "consecutive_failures": 0,
        },
        {
            "source": "legacy",
            "rate_limit": 20,
            "requests_remaining": 20,
            "reset_at": reset_at,
            "last_error": None,
            "last_error_at": None,
            "consecutive_failures": 0,
        },
    ]
    await _upsert_ignore(session, ConnectorState, rows, ["source"])


# ---------------------------------------------------------------------------
# Idempotency / operations / audit log examples
# ---------------------------------------------------------------------------


async def seed_examples(session: AsyncSession, order_rows: list[dict[str, Any]], customer_ids: dict[str, Any]) -> None:
    reference_order = next(row for row in order_rows if row["external_id"] == "ACME-ORD-0002")
    idempotency_row = {
        "id": deterministic_uuid("idempotency_key", "seed-create-order-001:create_order"),
        "key": "seed-create-order-001",
        "operation": "create_order",
        "request_hash": deterministic_hash("create_order", str(reference_order["id"])),
        "status": "completed",
        "response_payload": {"order_id": str(reference_order["id"]), "status": "confirmed"},
        "expires_at": None,
    }
    await _upsert_ignore(session, IdempotencyKey, [idempotency_row], ["key", "operation"])

    customer_id = customer_ids["ACME-CUST-0001"]
    operation_id = deterministic_uuid("operation", "seed-update-customer-001")
    operation_row = {
        "id": operation_id,
        "operation_type": "update_customer",
        "actor": "system",
        "target_type": "customer",
        "target_id": customer_id,
        "status": "completed",
        "dry_run": False,
        "confirmation_required": True,
        "confirmed": True,
        "before_state": {"status": "active"},
        "after_state": {"status": "active"},
        "metadata_": {"note": "seed example: harmless no-op status refresh"},
        "confirmed_at": _NOW - timedelta(days=2),
        "completed_at": _NOW - timedelta(days=2),
        "expires_at": None,
    }
    await _upsert_ignore(session, Operation, [operation_row], ["id"])

    audit_row = {
        "id": deterministic_uuid("audit_log", "seed-update-customer-001"),
        "operation_id": operation_id,
        "actor": "system",
        "tool_name": "update_customer",
        "action": "update",
        "target_type": "customer",
        "target_id": customer_id,
        "arguments_hash": deterministic_hash("update_customer", str(customer_id)),
        "result": "success",
        "metadata_": None,
        "created_at": _NOW - timedelta(days=2),
    }
    await _upsert_ignore(session, AuditLog, [audit_row], ["id"])


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

_SUMMARY_MODELS: list[tuple[str, type]] = [
    ("Customers", Customer),
    ("Products", Product),
    ("Orders", Order),
    ("Order items", OrderItem),
    ("Capabilities", Capability),
    ("Connector states", ConnectorState),
    ("Idempotency records", IdempotencyKey),
    ("Operations", Operation),
    ("Audit logs", AuditLog),
]


async def _print_summary(session: AsyncSession) -> None:
    print("Database seed complete.\n")
    for label, model in _SUMMARY_MODELS:
        count = await session.scalar(select(func.count()).select_from(model))
        print(f"{label}: {count}")


async def run_seed() -> None:
    settings = get_settings()
    session_factory = get_sessionmaker()
    async with session_factory() as session:
        async with session.begin():
            customer_ids = await seed_customers(session)
            await seed_bulk_inactive_customers(session, settings.bulk_inactive_customers)
            product_catalog = await seed_products(session)
            order_rows, _item_rows = await seed_orders_and_items(session, customer_ids, product_catalog)
            await seed_capabilities(session)
            await seed_connector_state(session)
            await seed_examples(session, order_rows, customer_ids)
        await _print_summary(session)


def main() -> None:
    asyncio.run(run_seed())


if __name__ == "__main__":
    main()
