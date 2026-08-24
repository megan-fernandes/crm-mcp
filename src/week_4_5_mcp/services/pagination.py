import base64
import binascii
import json
from typing import Any

from week_4_5_mcp.errors import InvalidCursorError
from week_4_5_mcp.mcp_schemas import PaginationInfo

MIN_PAGE_SIZE = 1
MAX_PAGE_SIZE = 200


def encode_cursor(source: str, native_cursor: str | None) -> str:
    payload = json.dumps({"source": source, "cursor": native_cursor}).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii")


def decode_cursor(cursor: str) -> tuple[str, str | None]:
    try:
        payload: dict[str, Any] = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")))
        return payload["source"], payload["cursor"]
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise InvalidCursorError(f"Invalid cursor: {cursor!r}") from exc


def to_pagination_info(source: str, native_cursor: str | None, has_more: bool) -> PaginationInfo:
    """`native_cursor=None` with `has_more=True` means "start of `source`" -- used when chaining
    from one exhausted connector into the next during a cross-source (source=None) search."""
    if not has_more:
        return PaginationInfo(next_cursor=None, has_more=False)
    return PaginationInfo(next_cursor=encode_cursor(source, native_cursor), has_more=True)


def clamp_page_size(page_size: int) -> int:
    return max(MIN_PAGE_SIZE, min(MAX_PAGE_SIZE, page_size))
