"""Access control for the /api routes.

Logins and tokens belong to core-auth-service. The API gateway verifies each request's token
there, then calls this service with the internal service token and the caller's identity
(X-User-ID, X-User-Role). Learners may only call the routes in SALES_ROUTES."""
import base64
import hmac
import re
import secrets
from hashlib import sha256
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse

from .config import ROOT_DIR, get_settings


def _load_secret() -> str:
    """Return the token signing secret: from settings, else .auth_secret, else a new one saved there."""
    configured = get_settings().auth_secret
    if configured:
        return configured
    secret_file = ROOT_DIR / ".auth_secret"
    if secret_file.exists():
        return secret_file.read_text(encoding="utf-8").strip()
    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


AUTH_SECRET = _load_secret()

# Service-to-service credential (the gateway and the services), derived from the shared secret.
INTERNAL_TOKEN = hmac.new(AUTH_SECRET.encode(), b"internal-service-token", sha256).hexdigest()

PUBLIC_ROUTES = {("POST", "/api/auth/login"), ("GET", "/api/health"), ("GET", "/api/roleplay/health")}

# (method, path regex) pairs a sales user may call. `{uid}` must equal the caller's own id.
SALES_ROUTES = [
    ("GET", r"/api/bootstrap"),
    ("GET", r"/api/policies/\d+/pdf"),
    ("GET", r"/api/ai/status"),
    ("POST", r"/api/ai/chat"),
    ("POST", r"/api/learning/study-notes"),
    ("POST", r"/api/progress"),
    ("GET", r"/api/roleplay/scenarios(/\d+)?"),
    ("POST", r"/api/roleplay/sessions"),
    ("POST", r"/api/roleplay/sessions/\d+/(message|end|abandon)"),
    ("GET", r"/api/roleplay/sessions/\d+/report"),
    ("GET", r"/api/roleplay/attempts"),
    ("GET", r"/api/roleplay/my-path"),
    ("GET", r"/api/roleplay/documents"),
    ("POST", r"/api/roleplay/documents/ingest"),
]


def create_token(user: Any) -> str:
    """Create a signed login token for a user (old monolith format: id, role and an HMAC)."""
    user_id = getattr(user, "id", user)
    user_role = getattr(user, "role", "sales")
    payload = f"{user_id}:{user_role}"
    signature = hmac.new(AUTH_SECRET.encode(), payload.encode(), sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{payload}:{signature}".encode()).decode()


def verify_token(token: str) -> tuple[int, str] | None:
    """Check a token's signature and return (user id, role), or None if it is invalid."""
    try:
        decoded = base64.urlsafe_b64decode(token.encode()).decode()
        payload, signature = decoded.rsplit(":", 1)
        expected = hmac.new(AUTH_SECRET.encode(), payload.encode(), sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return None
        user_id, role = payload.split(":", 1)
        return int(user_id), role
    except Exception:
        return None


def _sales_may_call(method: str, path: str, user_id: int) -> bool:
    """True when a learner is allowed to call this method and path."""
    for allowed_method, pattern in SALES_ROUTES:
        if method == allowed_method and re.fullmatch(pattern.replace("{uid}", str(user_id)), path):
            return True
    return False


def _deny(status: int, detail: str) -> JSONResponse:
    """A JSON error response with the given status."""
    return JSONResponse(status_code=status, content={"detail": detail})


async def auth_middleware(request: Request, call_next):
    """Every /api call comes through the API gateway, which has verified the login with
    core-auth-service and sends the caller's identity with the service token.
    Direct Bearer tokens are also supported for test client runs."""
    path, method = request.url.path, request.method
    if not path.startswith("/api/") or method == "OPTIONS" or (method, path) in PUBLIC_ROUTES:
        return await call_next(request)

    # Direct Bearer token support (test suites and standalone invocations)
    auth_header = request.headers.get("authorization", "")
    token = auth_header[7:] if auth_header.lower().startswith("bearer ") else request.query_params.get("token", "")
    if token:
        claims = verify_token(token)
        if claims:
            user_id, role = claims
            if role != "admin" and not _sales_may_call(method, path, user_id):
                return _deny(403, "Admin access required")
            request.state.user_id = user_id
            request.state.role = role
            request.state.user = type("AuthUser", (), {"id": user_id, "role": role})()
            return await call_next(request)

    presented = request.headers.get("x-internal-token", "")
    if not hmac.compare_digest(presented, INTERNAL_TOKEN):
        return _deny(401, "Not authenticated")
    if path.startswith("/api/internal/"):  # service-to-service
        request.state.user_id = None
        request.state.role = "internal"
        return await call_next(request)

    user_id, role = request.headers.get("x-user-id", ""), request.headers.get("x-user-role", "")
    if not user_id.isdigit() or not role:
        return _deny(401, "Not authenticated")
    if role != "admin" and not _sales_may_call(method, path, int(user_id)):
        return _deny(403, "Admin access required")
    request.state.user_id = int(user_id)
    request.state.role = role
    request.state.user = type("AuthUser", (), {"id": int(user_id), "role": role})()
    return await call_next(request)
