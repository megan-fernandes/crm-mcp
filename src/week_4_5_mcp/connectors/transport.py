from typing import Any

import httpx
from fastapi import FastAPI

from week_4_5_mcp.errors import NonTransientConnectorError


class ApiClient:
    """A consistent httpx wrapper for one mock upstream CRM's FastAPI app -- speaks real HTTP
    (routing, status codes, validation) over ASGI in-process, without needing that app to
    actually be running as a server."""

    def __init__(self, source: str, app: FastAPI, base_url: str) -> None:
        self._source = source
        self._app = app
        self._base_url = base_url

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=self._app), base_url=self._base_url)

    async def get_or_none(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        async with self._client() as client:
            resp = await client.get(url, params=params)
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise NonTransientConnectorError(self._source, resp.status_code)
        return resp.json()

    async def request_json(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        async with self._client() as client:
            resp = await client.request(method, url, **kwargs)
        if resp.status_code >= 400:
            raise NonTransientConnectorError(self._source, resp.status_code)
        return resp.json()
