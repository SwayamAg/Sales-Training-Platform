"""Who is calling. Until core-auth-service exists the monolith answers (GET /api/auth/me);
results are cached briefly so service routes don't add a round trip per request."""
import time
from typing import Dict, Tuple

import httpx
from fastapi import HTTPException, Request

from .config import settings
from .context import ctx

_cache: Dict[str, Tuple[float, dict]] = {}


def bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    # plain links (e.g. "View PDF") send ?token= instead of a header
    return header[7:] if header.lower().startswith("bearer ") else request.query_params.get("token", "")


async def identify(request: Request) -> dict:
    token = bearer_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    hit = _cache.get(token)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    try:
        response = await ctx.ups.monolith.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Cannot verify the login: monolith unreachable ({exc})")
    if response.status_code in (401, 403):
        raise HTTPException(status_code=401, detail="Not authenticated")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="Cannot verify the login right now")
    identity = response.json()
    _cache[token] = (time.monotonic() + settings.identity_cache_seconds, identity)
    return identity


async def require_admin(request: Request) -> dict:
    identity = await identify(request)
    if identity.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return identity


def user_headers(request: Request, identity: dict) -> Dict[str, str]:
    """Caller's token for the monolith, verified identity for the services (they never read ids from bodies)."""
    return {"Authorization": f"Bearer {bearer_token(request)}", "X-User-ID": str(identity["id"]),
            "X-User-Role": identity["role"], "X-User-Channel": identity.get("channel") or ""}
