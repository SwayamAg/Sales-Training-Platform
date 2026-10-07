"""Access control for the /api routes.

Logins and tokens belong to core-auth-service. The API gateway verifies each request's token
there, then calls this service with the internal service token and the caller's identity
(X-User-ID, X-User-Role). Learners may only call the routes in SALES_ROUTES."""
import hmac
import re
import secrets
from hashlib import sha256

from fastapi import Request
from fastapi.responses import JSONResponse

from .config import ROOT_DIR, get_settings


def _load_secret() -> str:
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

PUBLIC_ROUTES = {("GET", "/api/health")}

# (method, path regex) pairs a sales user may call. `{uid}` must equal the caller's own id.
SALES_ROUTES = [
    ("GET", r"/api/bootstrap"),
    ("GET", r"/api/policies/\d+/pdf"),
    ("GET", r"/api/ai/status"),
    ("POST", r"/api/ai/chat"),
    ("POST", r"/api/learning/study-notes"),
    ("POST", r"/api/progress"),
]


def _sales_may_call(method: str, path: str, user_id: int) -> bool:
    for allowed_method, pattern in SALES_ROUTES:
        if method == allowed_method and re.fullmatch(pattern.replace("{uid}", str(user_id)), path):
            return True
    return False


def _deny(status: int, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": detail})


async def auth_middleware(request: Request, call_next):
    """Every /api call comes through the API gateway, which has verified the login with
    core-auth-service and sends the caller's identity with the service token."""
    path, method = request.url.path, request.method
    if not path.startswith("/api/") or method == "OPTIONS" or (method, path) in PUBLIC_ROUTES:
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
    return await call_next(request)
