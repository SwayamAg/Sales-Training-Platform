"""Test helper shared by the service suites: call an app that runs inside a TestClient from async code."""
import asyncio

import httpx
from fastapi.testclient import TestClient


HOP_HEADERS = {"host", "content-length", "transfer-encoding", "connection"}


def _through(client: TestClient, request: httpx.Request, body: bytes):
    """Send an httpx request through a TestClient's public API. Starlette builds its TestClient on httpx2
    when that is installed (the Anthropic SDK needs it), so its private transport cannot be handed to
    plain-httpx clients; going through client.request() works with either library."""
    headers = [(k, v) for k, v in request.headers.multi_items() if k.lower() not in HOP_HEADERS]
    return client.request(request.method, str(request.url), headers=headers, content=body, follow_redirects=False)


class ClientTransport(httpx.BaseTransport):
    """Lets sync httpx clients reach an app inside a TestClient."""

    def __init__(self, client: TestClient):
        self.client = client

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        response = _through(self.client, request, request.read())
        return httpx.Response(response.status_code, headers=list(response.headers.multi_items()),
                              stream=httpx.ByteStream(response.content))


class ThreadedTransport(httpx.AsyncBaseTransport):
    """Lets async clients reach an app inside a TestClient (so its startup / lifespan has run)."""

    def __init__(self, client: TestClient):
        self.client = client

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body = await request.aread()
        response = await asyncio.to_thread(_through, self.client, request, body)
        # an unread stream, as from the network (content= would be pre-read and break streaming proxies)
        return httpx.Response(response.status_code, headers=list(response.headers.multi_items()),
                              stream=httpx.ByteStream(response.content))


def use_temp_databases(tmp, legacy_db) -> None:
    """Point core-auth-service, assessment-engine and roleplay-service at their own databases in `tmp`;
    on start-up they import from `legacy_db` (a copy of training.db), just as they do from the real one."""
    from .assessment_engine.config import settings as engine
    from .core_auth_service.config import settings as auth
    from .roleplay_service.config import settings as roleplay
    auth.database_url = f"sqlite:///{(tmp / 'auth.db').as_posix()}"
    auth.legacy_db_path = legacy_db
    auth.seed_credentials_path = tmp / "seed_credentials.txt"
    auth.scrypt_n = 2 ** 10  # cheap hashes: the format and checks are the same
    engine.database_url = f"sqlite:///{(tmp / 'assessment.db').as_posix()}"
    engine.legacy_db_path = legacy_db
    roleplay.database_url = f"sqlite:///{(tmp / 'roleplay.db').as_posix()}"
    roleplay.legacy_db_path = legacy_db


def auth_db():
    """A session on core-auth-service's own database (after its start-up ran)."""
    from .core_auth_service import models
    return models._sessions()


def people(learners: int = 2):
    """(id, channel) of an active admin and of the first active learners, from core-auth-service."""
    from .core_auth_service.models import User
    db = auth_db()
    try:
        admin = db.query(User).filter(User.role == "admin", User.active == 1).first()
        found = db.query(User).filter(User.role == "sales", User.active == 1).limit(learners).all()
        assert admin and len(found) == learners, "the database copy needs an active admin and learners"
        return (admin.id, admin.channel), [(u.id, u.channel) for u in found]
    finally:
        db.close()


def as_user(user, role: str) -> dict:
    """The identity headers the gateway sends for a verified (id, channel) user."""
    return {"X-User-ID": str(user[0]), "X-User-Role": role, "X-User-Channel": user[1] or "HSBC"}


def token_for(user_id: int) -> str:
    """A real login token, as core-auth-service issues at sign-in."""
    from .core_auth_service import tokens
    from .core_auth_service.models import User
    db = auth_db()
    try:
        return tokens.issue(db.get(User, user_id))
    finally:
        db.close()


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


def monolith_llm_off() -> None:
    """The monolith has no on/off switch for its model; point it at a closed port so its AI routes
    take their documented offline paths whatever models are installed on this machine."""
    from backend.config import get_settings
    settings = get_settings()
    settings.ollama_mode = "local"
    settings.llm_provider = "ollama"
    settings.local_ollama_endpoint = "http://127.0.0.1:9/api/chat"
    settings.ollama_base_url = "http://127.0.0.1:9"  # what llm_provider (local chat, roleplay engine) calls
    from backend import llm_provider
    llm_provider._active_provider = None  # rebuilt from the closed port on next use
