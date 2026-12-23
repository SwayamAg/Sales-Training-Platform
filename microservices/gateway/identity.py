"""Who is calling: core-auth-service verifies the token (signature, expiry, revocation, active
account); results are cached briefly so a page load does not verify the same token many times.

Downstream services never see the user's token: the gateway sends the internal service token
plus the verified identity (X-User-ID / X-User-Role / X-User-Channel)."""
import time
from typing import Dict, Tuple

import httpx
from fastapi import HTTPException, Request

from .config import settings
from .context import ctx

_cache: Dict[str, Tuple[float, dict]] = {}


def bearer_token(request: Request) -> str:
    """Return the login token from the Authorization header, or from ?token= on plain links."""
    header = request.headers.get("authorization", "")
    # plain links (e.g. "View PDF") send ?token= instead of a header
    return header[7:] if header.lower().startswith("bearer ") else request.query_params.get("token", "")


async def identify(request: Request) -> dict:
    """Verify the request's login token with core-auth-service and return the user's identity.

    Results are cached briefly (never past the token's expiry) so each request does not call auth.
    """
    token = bearer_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    hit = _cache.get(token)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    try:
        response = await ctx.ups.auth.post("/auth/verify", json={"token": token}, headers=ctx.ups.internal_headers())
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Cannot verify the login: core-auth-service unreachable ({exc})")
    if response.status_code in (401, 403):
        raise HTTPException(status_code=401, detail="Not authenticated")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="Cannot verify the login right now")
    identity = response.json()
    # never cache past the token's own expiry
    ttl = min(settings.identity_cache_seconds, max(0, identity.get("seconds_left", 0)))
    _cache[token] = (time.monotonic() + ttl, identity)
    return identity


def forget_user(user_id: int) -> None:
    """After an admin changes a user (deactivated, new password or role), stop trusting cached checks."""
    for token, (_, identity) in list(_cache.items()):
        if identity.get("id") == user_id:
            _cache.pop(token, None)


async def require_admin(request: Request) -> dict:
    """FastAPI dependency: the verified identity, which must be an admin (403 otherwise)."""
    identity = await identify(request)
    if identity.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return identity


def user_headers(request: Request, identity: dict) -> Dict[str, str]:
    """Service token and the verified identity, for every service (they never read ids from bodies)."""
    return {**ctx.ups.internal_headers(), "X-User-ID": str(identity["id"]), "X-User-Role": identity["role"],
            "X-User-Channel": identity.get("channel") or ""}
