"""HTTP clients for the services behind the gateway, and upstream error handling."""
import hashlib
import hmac
from typing import Dict, Optional

import httpx
from fastapi import HTTPException

from .config import settings

# Tests replace the network with in-process apps: {"monolith": transport, "mcq": ..., ...}
TRANSPORTS: Dict[str, httpx.AsyncBaseTransport] = {}


class _ServiceToken(httpx.Auth):
    """Adds the service token to every request (pdf, mcq-gen and video-gen accept nothing else, SEC-13)."""

    def __init__(self, upstreams: "Upstreams"):
        """Keep the Upstreams object that knows the token."""
        self.upstreams = upstreams

    def auth_flow(self, request: httpx.Request):
        """Add the X-Internal-Token header to the request."""
        request.headers.update(self.upstreams.internal_headers())
        yield request


class Upstreams:
    """One HTTP client per upstream service, created at startup and shared by all routes."""
    def __init__(self):
        """Create the clients; pdf, mcq and video clients sign every request with the service token."""
        def client(name: str, url: str, auth: Optional[httpx.Auth] = None) -> httpx.AsyncClient:
            """Create a client for one service (tests can swap its transport)."""
            return httpx.AsyncClient(base_url=url, timeout=settings.upstream_timeout, transport=TRANSPORTS.get(name), auth=auth)
        self.auth = client("auth", settings.auth_url)
        self.monolith = client("monolith", settings.monolith_url)
        self.pdf = client("pdf", settings.pdf_service_url, _ServiceToken(self))
        self.mcq = client("mcq", settings.mcq_service_url, _ServiceToken(self))
        self.video = client("video", settings.video_service_url, _ServiceToken(self))
        self.assessment = client("assessment", settings.assessment_service_url)
        self.roleplay = client("roleplay", settings.roleplay_service_url)
        self.analytics = client("analytics", settings.analytics_service_url)
        self._internal_token: Optional[str] = None

    async def aclose(self) -> None:
        """Close every client."""
        for c in (self.auth, self.monolith, self.pdf, self.mcq, self.video, self.assessment, self.roleplay, self.analytics):
            await c.aclose()

    def internal_headers(self) -> Dict[str, str]:
        """The service credential every service checks (see backend/auth.py, common/service_auth.py)."""
        if self._internal_token is None:
            secret = settings.auth_secret
            secret_file = settings.project_root / ".auth_secret"
            if not secret and secret_file.exists():
                secret = secret_file.read_text(encoding="utf-8").strip()
            if not secret:
                raise HTTPException(status_code=503, detail="Gateway has no auth secret; start the monolith once to create .auth_secret")
            self._internal_token = hmac.new(secret.encode(), b"internal-service-token", hashlib.sha256).hexdigest()
        return {"X-Internal-Token": self._internal_token}


def detail_of(response: httpx.Response) -> str:
    """Return a readable error message from a failed upstream response."""
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = None
    if isinstance(detail, list):  # FastAPI validation errors
        detail = "; ".join(f"{'.'.join(map(str, d.get('loc', [])))}: {d.get('msg')}" for d in detail)
    return detail or response.text[:300] or f"Upstream returned {response.status_code}"


def check(response: httpx.Response) -> httpx.Response:
    """Pass an upstream's error through with its status and message."""
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=detail_of(response))
    return response


async def call(client: httpx.AsyncClient, method: str, url: str, **kwargs) -> httpx.Response:
    """Request that turns an unreachable service into a clear 502."""
    try:
        return check(await client.request(method, url, **kwargs))
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Upstream service at {client.base_url} is unreachable: {exc}")
