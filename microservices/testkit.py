"""Test helper shared by the service suites: call an app that runs inside a TestClient from async code."""
import asyncio

import httpx
from fastapi.testclient import TestClient


class ThreadedTransport(httpx.AsyncBaseTransport):
    """Lets async clients reach an app inside a TestClient (so its startup / lifespan has run)."""

    def __init__(self, client: TestClient):
        self.client = client

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body = await request.aread()
        sync_request = httpx.Request(request.method, request.url, headers=request.headers, content=body)
        response = await asyncio.to_thread(self.client._transport.handle_request, sync_request)
        content = await asyncio.to_thread(response.read)
        # an unread stream, as from the network (content= would be pre-read and break streaming proxies)
        return httpx.Response(response.status_code, headers=response.headers, stream=httpx.ByteStream(content))
