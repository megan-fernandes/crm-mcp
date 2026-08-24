from uuid import UUID

from week_4_5_mcp.connectors import all_sources, get_connector
from week_4_5_mcp.db.session import get_sessionmaker
from week_4_5_mcp.errors import InvalidCursorError
from week_4_5_mcp.mcp.instance import mcp
from week_4_5_mcp.mcp_schemas import Customer, CustomerSearchResult, PaginationInfo
from week_4_5_mcp.services import pagination
from week_4_5_mcp.services.connector_call import call_connector
from week_4_5_mcp.services.lookup import resolve_customer
from week_4_5_mcp.services.normalization import normalize_customer
from week_4_5_mcp.services.pagination import clamp_page_size


def _next_source(current: str) -> str | None:
    sources = all_sources()
    index = sources.index(current)
    return sources[index + 1] if index + 1 < len(sources) else None


def _resolve_start(source: str | None, cursor: str | None) -> tuple[str, str | None]:
    if source is not None:
        if cursor is None:
            return source, None
        decoded_source, native_cursor = pagination.decode_cursor(cursor)
        if decoded_source != source:
            raise InvalidCursorError(f"Cursor was issued for source {decoded_source!r}, not {source!r}")
        return source, native_cursor
    if cursor is None:
        return all_sources()[0], None
    return pagination.decode_cursor(cursor)


@mcp.tool()
async def search_customers(
    query: str | None = None,
    source: str | None = None,
    status: str | None = None,
    page_size: int = 20,
    cursor: str | None = None,
) -> CustomerSearchResult:
    """
    Search for customers by name substring, source connector, and/or status, with pagination.

    Use this to find customers before reading or changing anything about them. Read-only;
    never mutates data. `source` selects a single connector ('acme' or 'legacy'); omit it to
    search across all connectors in a fixed order. Pass the `next_cursor` from a previous
    result's `pagination` back in as `cursor` to fetch the next page -- the cursor is opaque
    and hides whether the underlying connector uses cursor- or page-based pagination.
    """
    page_size = clamp_page_size(page_size)
    current_source, native_cursor = _resolve_start(source, cursor)

    async with get_sessionmaker()() as session:
        connector = get_connector(current_source)
        raw_page = await call_connector(
            session,
            current_source,
            lambda: connector.search_customers(query=query, status=status, cursor=native_cursor, page_size=page_size),
        )
        items = [normalize_customer(raw, current_source) for raw in raw_page.items]

        if raw_page.has_more:
            page_info = pagination.to_pagination_info(current_source, raw_page.next_cursor, True)
        elif source is None and (next_source := _next_source(current_source)) is not None:
            page_info = pagination.to_pagination_info(next_source, None, True)
        else:
            page_info = PaginationInfo(next_cursor=None, has_more=False)

        await session.commit()
        return CustomerSearchResult(items=items, pagination=page_info)


@mcp.tool()
async def get_customer(customer_id: UUID) -> Customer:
    """
    Fetch a single customer by the gateway's internal id (from a prior search_customers result).

    Read-only; never mutates data. Raises if no customer has that id.
    """
    async with get_sessionmaker()() as session:
        row = await resolve_customer(session, customer_id)
        connector = get_connector(row.source)
        raw = await call_connector(session, row.source, lambda: connector.get_customer(external_id=row.external_id))
        await session.commit()
        return normalize_customer(raw, row.source)
