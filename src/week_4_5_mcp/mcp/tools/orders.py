from uuid import UUID

from week_4_5_mcp.connectors import all_sources, get_connector
from week_4_5_mcp.db.session import get_sessionmaker
from week_4_5_mcp.errors import InvalidCursorError
from week_4_5_mcp.mcp.instance import mcp
from week_4_5_mcp.mcp_schemas import Order, OrderSearchResult, PaginationInfo
from week_4_5_mcp.services import pagination
from week_4_5_mcp.services.connector_call import call_connector
from week_4_5_mcp.services.lookup import resolve_customer, resolve_order
from week_4_5_mcp.services.normalization import normalize_order
from week_4_5_mcp.services.pagination import clamp_page_size


def _next_source(current: str) -> str | None:
    sources = all_sources()
    index = sources.index(current)
    return sources[index + 1] if index + 1 < len(sources) else None


@mcp.tool()
async def search_orders(
    customer_id: UUID | None = None,
    source: str | None = None,
    status: str | None = None,
    page_size: int = 20,
    cursor: str | None = None,
) -> OrderSearchResult:
    """
    Search for orders, optionally scoped to one customer and/or connector source, with pagination.

    Use this to find orders before reading or changing anything about them. Read-only; never
    mutates data. `customer_id` is the gateway's internal customer id (from search_customers /
    get_customer) -- if given, it pins the search to that customer's own connector, overriding
    `source`. Pass the previous result's `pagination.next_cursor` back as `cursor` for the next page.
    """
    page_size = clamp_page_size(page_size)

    async with get_sessionmaker()() as session:
        customer_external_id: str | None = None
        if customer_id is not None:
            customer_row = await resolve_customer(session, customer_id)
            source = customer_row.source
            customer_external_id = customer_row.external_id

        if source is not None:
            current_source = source
            native_cursor = None
            if cursor is not None:
                decoded_source, native_cursor = pagination.decode_cursor(cursor)
                if decoded_source != source:
                    raise InvalidCursorError(f"Cursor was issued for source {decoded_source!r}, not {source!r}")
        elif cursor is None:
            current_source, native_cursor = all_sources()[0], None
        else:
            current_source, native_cursor = pagination.decode_cursor(cursor)

        connector = get_connector(current_source)
        raw_page = await call_connector(
            session,
            current_source,
            lambda: connector.search_orders(
                customer_external_id=customer_external_id, status=status, cursor=native_cursor, page_size=page_size
            ),
        )
        items = [normalize_order(raw, current_source) for raw in raw_page.items]

        if raw_page.has_more:
            page_info = pagination.to_pagination_info(current_source, raw_page.next_cursor, True)
        elif source is None and (next_source := _next_source(current_source)) is not None:
            page_info = pagination.to_pagination_info(next_source, None, True)
        else:
            page_info = PaginationInfo(next_cursor=None, has_more=False)

        await session.commit()
        return OrderSearchResult(items=items, pagination=page_info)


@mcp.tool()
async def get_order(order_id: UUID) -> Order:
    """
    Fetch a single order (with its customer and line items) by the gateway's internal id.

    Read-only; never mutates data. Raises if no order has that id.
    """
    async with get_sessionmaker()() as session:
        row = await resolve_order(session, order_id)
        connector = get_connector(row.source)
        raw = await call_connector(session, row.source, lambda: connector.get_order(external_id=row.external_id))
        await session.commit()
        return normalize_order(raw, row.source)
