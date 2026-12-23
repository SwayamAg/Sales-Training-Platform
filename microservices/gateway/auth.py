"""Sign-in and user, team and channel management, now served by core-auth-service."""
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from .context import ctx
from .identity import forget_user, identify, user_headers
from .upstreams import detail_of

router = APIRouter()


async def _relay(request: Request, method: str, path: str, identity: dict = None, **kwargs: Any) -> JSONResponse:
    """Send a request to core-auth-service as the logged-in user and return its JSON answer.

    Answers 502 when the service cannot be reached; its own errors are passed through.
    """
    identity = identity or await identify(request)
    try:
        response = await ctx.ups.auth.request(method, path, headers=user_headers(request, identity), **kwargs)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"core-auth-service is unreachable: {exc}")
    if response.status_code >= 400:
        return JSONResponse(status_code=response.status_code, content={"detail": detail_of(response)})
    return JSONResponse(status_code=response.status_code, content=response.json())


async def _json(request: Request) -> Any:
    """Return the request's JSON body, or {} when it has none."""
    return await request.json() if await request.body() else {}


@router.post("/api/auth/login")
async def login(request: Request):
    """Open route. The client address goes along for the per-IP login limit (SEC-09)."""
    try:
        response = await ctx.ups.auth.post("/auth/login", json=await _json(request),
                                           headers={"X-Forwarded-For": request.client.host if request.client else ""})
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"core-auth-service is unreachable: {exc}")
    headers = {"Retry-After": response.headers["retry-after"]} if "retry-after" in response.headers else None
    content = response.json() if response.status_code < 400 else {"detail": detail_of(response)}
    return JSONResponse(status_code=response.status_code, content=content, headers=headers)


# ── Users ────────────────────────────────────────────────────────────────────
@router.get("/api/users")
async def list_users(request: Request):
    """List all users (admins only, checked by core-auth-service)."""
    return await _relay(request, "GET", "/users")


@router.post("/api/users")
async def create_user(request: Request):
    """Create a user."""
    return await _relay(request, "POST", "/users", json=await _json(request))


@router.put("/api/users/{user_id}")
async def update_user(user_id: int, request: Request):
    """Update a user, then drop them from the identity cache so the change applies at once."""
    response = await _relay(request, "PUT", f"/users/{user_id}", json=await _json(request))
    forget_user(user_id)
    return response


@router.delete("/api/users/{user_id}")
async def deactivate_user(user_id: int, request: Request):
    """Deactivate a user, then drop them from the identity cache so they are signed out at once."""
    response = await _relay(request, "DELETE", f"/users/{user_id}")
    forget_user(user_id)
    return response


@router.post("/api/users/{user_id}/activate")
async def activate_user(user_id: int, request: Request):
    """Reactivate a deactivated user."""
    return await _relay(request, "POST", f"/users/{user_id}/activate")


# ── Teams and channels ───────────────────────────────────────────────────────
@router.get("/api/admin/teams")
async def list_teams(request: Request):
    """List all teams."""
    return await _relay(request, "GET", "/teams")


@router.post("/api/admin/teams")
async def create_team(request: Request):
    """Create a team."""
    return await _relay(request, "POST", "/teams", json=await _json(request))


@router.delete("/api/admin/teams/{team_id}")
async def delete_team(team_id: int, request: Request):
    """Delete a team."""
    return await _relay(request, "DELETE", f"/teams/{team_id}")


@router.put("/api/admin/teams/{team_id}/members")
async def set_members(team_id: int, request: Request):
    """Replace a team's member list."""
    return await _relay(request, "PUT", f"/teams/{team_id}/members", json=await _json(request))


@router.get("/api/policies/channels")
async def list_channels(request: Request):
    """List the sales channels."""
    return await _relay(request, "GET", "/channels")


@router.post("/api/channels")
async def add_channel(request: Request):
    """Add a sales channel."""
    return await _relay(request, "POST", "/channels", json=await _json(request))


@router.delete("/api/channels/{name}")
async def delete_channel(name: str, request: Request):
    """Delete a sales channel by name."""
    return await _relay(request, "DELETE", f"/channels/{name}")
