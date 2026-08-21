import hashlib
import uuid
from decimal import Decimal

SEED_NAMESPACE = uuid.UUID("2c9c6a0e-9d3a-4f2b-8f7e-1a2b3c4d5e6f")


def deterministic_uuid(namespace: str, value: str) -> uuid.UUID:
    return uuid.uuid5(SEED_NAMESPACE, f"{namespace}:{value}")


def deterministic_hash(*parts: str) -> str:
    return hashlib.sha256(":".join(parts).encode("utf-8")).hexdigest()


def line_total(unit_price: Decimal, quantity: int) -> Decimal:
    return (unit_price * quantity).quantize(Decimal("0.01"))
