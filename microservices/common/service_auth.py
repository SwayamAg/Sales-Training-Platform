"""The service token for services the browser never calls directly (pdf, mcq-gen, video-gen).

SEC-13: these used to answer anyone, with CORS open to every origin, so any web page open on
the same machine could read the question bank (answers included) or delete documents. Now
every route except /health needs the token the gateway and the other services present:
HMAC(shared secret, "internal-service-token"), the same one the monolith and core-auth check."""
import hashlib
import hmac
import secrets
from pathlib import Path
from typing import Dict, Iterable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class _Secret(BaseSettings):
    """Reads TRAINING_AUTH_SECRET from the environment or .env."""
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")
    auth_secret: str = Field("", validation_alias=AliasChoices("TRAINING_AUTH_SECRET"))


_token = None


def internal_token() -> str:
    """Derived from TRAINING_AUTH_SECRET or .auth_secret (created on first use, as the monolith does)."""
    global _token
    if _token is None:
        secret = _Secret().auth_secret
        if not secret:
            path = PROJECT_ROOT / ".auth_secret"
            if not path.exists():
                path.write_text(secrets.token_hex(32), encoding="utf-8")
            secret = path.read_text(encoding="utf-8").strip()
        _token = hmac.new(secret.encode(), b"internal-service-token", hashlib.sha256).hexdigest()
    return _token


def internal_headers() -> Dict[str, str]:
    """Headers that let one service call another service's internal routes."""
    return {"X-Internal-Token": internal_token()}


def require_service_token(app: FastAPI, open_paths: Iterable[str] = ("/health",)) -> None:
    """Refuse every request without the service token, except the open paths."""
    open_paths = set(open_paths)

    @app.middleware("http")
    async def _check(request: Request, call_next):
        """Reject requests without a valid service token, except on the open paths."""
        if request.url.path not in open_paths:
            presented = request.headers.get("x-internal-token", "")
            if not hmac.compare_digest(presented, internal_token()):
                return JSONResponse(status_code=401, content={"detail": "Service route: call it through the API gateway"})
        return await call_next(request)
