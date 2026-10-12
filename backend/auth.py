"""Login tokens and per-request access control for the /api routes.

Tokens are HMAC-signed "<user_id>:<role>" strings. Every /api request except
login and health needs a valid token for an active user. Sales users may only
call the learner-facing routes in SALES_ROUTES; everything else is admin-only.
"""
import base64
import hmac
import re
import secrets
from hashlib import sha256

from fastapi import Request
from fastapi.responses import JSONResponse

from .config import ROOT_DIR, get_settings
from .database import SessionLocal
from .models import User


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

PUBLIC_ROUTES = {("POST", "/api/auth/login"), ("GET", "/api/health"), ("GET", "/api/roleplay/health")}

# (method, path regex) pairs a sales user may call. `{uid}` must equal the caller's own id.
SALES_ROUTES = [
    ("GET", r"/api/bootstrap"),
    ("GET", r"/api/policies/channels"),
    ("GET", r"/api/policies/\d+/pdf"),
    ("GET", r"/api/ai/status"),
    ("POST", r"/api/ai/chat"),
    ("POST", r"/api/tts"),
    ("POST", r"/api/learning/study-notes"),
    ("POST", r"/api/progress"),
    ("GET", r"/api/users/{uid}/phases"),
    ("GET", r"/api/users/{uid}/progress"),
    ("POST", r"/api/users/{uid}/violation"),
    ("GET", r"/api/assessments/\d+/questions"),
    ("POST", r"/api/assessments/submit"),
    ("GET", r"/api/leads/practice"),
    ("POST", r"/api/leads/practice(/submit)?"),
    ("GET", r"/api/leads/\d+/guidance"),
    ("POST", r"/api/leads/\d+/(chat|evaluate)"),
    ("GET", r"/api/reports/leaderboard"),
    ("GET", r"/api/roleplay/scenarios(/\d+)?"),
    ("POST", r"/api/roleplay/sessions"),
    ("POST", r"/api/roleplay/sessions/\d+/(message|end)"),
    ("GET", r"/api/roleplay/sessions/\d+/report"),
    ("GET", r"/api/roleplay/attempts"),
    ("GET", r"/api/roleplay/documents"),
    ("POST", r"/api/roleplay/documents/ingest"),
]


def create_token(user: User) -> str:
    payload = f"{user.id}:{user.role}"
    signature = hmac.new(AUTH_SECRET.encode(), payload.encode(), sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{payload}:{signature}".encode()).decode()


def verify_token(token: str) -> tuple[int, str] | None:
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
    for allowed_method, pattern in SALES_ROUTES:
        if method == allowed_method and re.fullmatch(pattern.replace("{uid}", str(user_id)), path):
            return True
    return False


def _deny(status: int, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": detail})


async def auth_middleware(request: Request, call_next):
    path, method = request.url.path, request.method
    if not path.startswith("/api/") or method == "OPTIONS" or (method, path) in PUBLIC_ROUTES:
        return await call_next(request)

    header = request.headers.get("authorization", "")
    # Plain links (e.g. "View PDF") cannot send headers, so a ?token= query is accepted too
    token = header[7:] if header.lower().startswith("bearer ") else request.query_params.get("token", "")
    claims = verify_token(token) if token else None
    if not claims:
        return _deny(401, "Not authenticated")

    user_id, _ = claims
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        role = user.role if user and user.active else None
    finally:
        db.close()
    if role is None:
        return _deny(401, "Account is inactive or no longer exists")

    if role != "admin" and not _sales_may_call(method, path, user_id):
        return _deny(403, "Admin access required")

    request.state.user_id = user_id
    request.state.role = role
    return await call_next(request)
