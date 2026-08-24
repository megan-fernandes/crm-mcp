from week_4_5_mcp.connectors.acme import AcmeConnector
from week_4_5_mcp.connectors.base import CRMConnector
from week_4_5_mcp.connectors.legacy import LegacyConnector
from week_4_5_mcp.errors import ConnectorNotFoundError

_CONNECTORS: dict[str, CRMConnector] = {
    "acme": AcmeConnector(),
    "legacy": LegacyConnector(),
}


def get_connector(source: str) -> CRMConnector:
    try:
        return _CONNECTORS[source]
    except KeyError:
        raise ConnectorNotFoundError(f"Unknown connector source: {source!r}") from None


def all_sources() -> list[str]:
    return list(_CONNECTORS)


__all__ = ["CRMConnector", "get_connector", "all_sources"]
