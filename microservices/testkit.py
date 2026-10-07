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


def use_temp_databases(tmp, legacy_db) -> None:
    """Point assessment-engine and roleplay-service at their own databases in `tmp`; on start-up they
    import from `legacy_db` (a copy of training.db), just as they do from the real one."""
    from .assessment_engine.config import settings as engine
    from .roleplay_service.config import settings as roleplay
    engine.database_url = f"sqlite:///{(tmp / 'assessment.db').as_posix()}"
    engine.legacy_db_path = legacy_db
    roleplay.database_url = f"sqlite:///{(tmp / 'roleplay.db').as_posix()}"
    roleplay.legacy_db_path = legacy_db


def engine_db():
    """A session on assessment-engine's own database (after its start-up ran)."""
    from .assessment_engine import models
    return models._sessions()


def roleplay_db():
    """A session on roleplay-service's own database (after its start-up ran)."""
    from .roleplay_service import models
    return models._sessions()


class SkillRefreshRecorder(httpx.AsyncBaseTransport):
    """Stands in for analytics-service's skill refresh; records which users were refreshed."""

    def __init__(self):
        self.users = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.users.append(int(request.url.path.split("/")[2]))
        return httpx.Response(200, json={"ok": True})
