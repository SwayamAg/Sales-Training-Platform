"""Reports, coaching, phases, progress and leaderboard, now served by analytics-service."""
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from .context import ctx
from .identity import identify, require_admin, user_headers
from .upstreams import detail_of

router = APIRouter()


async def _relay(request: Request, identity: dict, method: str, path: str, params: Any = None) -> JSONResponse:
    try:
        response = await ctx.ups.analytics.request(method, path, headers=user_headers(request, identity), params=params)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"analytics-service is unreachable: {exc}")
    if response.status_code >= 400:
        return JSONResponse(status_code=response.status_code, content={"detail": detail_of(response)})
    return JSONResponse(status_code=response.status_code, content=response.json())


async def _own(request: Request, user_id: int) -> Any:
    identity = await identify(request)
    if identity.get("role") != "admin" and identity["id"] != user_id:
        raise HTTPException(status_code=403, detail="Admin access required")
    return identity


@router.get("/api/reports/executive")
async def executive(request: Request):
    params = {"user_ids": request.query_params["user_ids"]} if "user_ids" in request.query_params else None
    return await _relay(request, await require_admin(request), "GET", "/reports/executive", params)


@router.get("/api/reports/team-skills")
async def team_skills(request: Request):
    params = {k: v for k, v in request.query_params.items() if k in ("channel", "team_id") and v}
    return await _relay(request, await require_admin(request), "GET", "/reports/team-skills", params)


@router.post("/api/reports/executive/ai-summary")
async def executive_summary(request: Request):
    return await _relay(request, await require_admin(request), "POST", "/reports/executive/ai-summary")


@router.get("/api/reports/learner/{user_id}")
async def learner(user_id: int, request: Request):
    return await _relay(request, await require_admin(request), "GET", f"/reports/learner/{user_id}")


@router.post("/api/reports/learner/{user_id}/coaching")
async def coaching(user_id: int, request: Request):
    # a trainer, or the learner asking for their own coaching (written to them as "you")
    return await _relay(request, await _own(request, user_id), "POST", f"/reports/learner/{user_id}/coaching")


@router.get("/api/reports/leaderboard")
async def leaderboard(request: Request):
    return await _relay(request, await identify(request), "GET", "/reports/leaderboard")


@router.get("/api/users/{user_id}/phases")
async def phases(user_id: int, request: Request):
    return await _relay(request, await _own(request, user_id), "GET", f"/users/{user_id}/phases")


@router.get("/api/users/{user_id}/progress")
async def progress(user_id: int, request: Request):
    return await _relay(request, await _own(request, user_id), "GET", f"/users/{user_id}/progress")
