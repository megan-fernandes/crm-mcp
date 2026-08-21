import base64
import binascii

from fastapi import HTTPException, status


def encode_cursor(external_id: str) -> str:
    return base64.urlsafe_b64encode(external_id.encode("utf-8")).decode("ascii")


def decode_cursor(cursor: str) -> str:
    try:
        return base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Invalid cursor: {cursor!r}") from exc
