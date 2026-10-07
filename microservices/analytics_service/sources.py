"""Where the numbers come from: the owners' APIs, never their tables.

Calls to assessment-engine and roleplay-service carry the original caller's identity,
so a learner's request can only ever read that learner's own data there."""
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException

from ..common.identity import Caller
from ..common.auth_client import AuthClient
from ..common.monolith import MonolithClient
from .config import settings

# Tests replace the network with in-process apps: {"assessment": ..., "roleplay": ..., "monolith": ..., "auth": ...}
TRANSPORTS: Dict[str, httpx.AsyncBaseTransport] = {}


def _headers(who: Caller) -> Dict[str, str]:
    return {"X-User-ID": str(who.id), "X-User-Role": who.role, "X-User-Channel": who.channel or ""}


async def _get(name: str, url: str, path: str, who: Caller, params: Optional[dict] = None) -> Any:
    try:
        async with httpx.AsyncClient(base_url=url, timeout=settings.upstream_timeout, transport=TRANSPORTS.get(name)) as client:
            response = await client.get(path, params=params, headers=_headers(who))
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"{name} service unreachable: {exc}")
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"{name} service answered {response.status_code}: {response.text[:200]}")
    return response.json()


def _monolith() -> MonolithClient:
    return MonolithClient(settings.monolith_url, settings.upstream_timeout, settings.auth_secret,
                          settings.project_root, TRANSPORTS.get("monolith"))


async def tests(who: Caller) -> List[dict]:
    return await _get("assessment", settings.assessment_service_url, "/export/assessments", who)


async def test_attempts(who: Caller, user_id: Optional[int] = None) -> List[dict]:
    return await _get("assessment", settings.assessment_service_url, "/export/attempts", who,
                      {"user_id": user_id} if user_id is not None else None)


async def scores(who: Caller) -> List[dict]:
    return await _get("assessment", settings.assessment_service_url, "/export/scores", who)


async def calls(who: Caller, user_id: Optional[int] = None) -> List[dict]:
    return await _get("roleplay", settings.roleplay_service_url, "/export/attempts", who,
                      {"user_id": user_id} if user_id is not None else None)


async def call_rows(who: Caller) -> List[dict]:
    """Every call attempt row (practice calls and legacy lead-practice quizzes) the caller may see."""
    return await _get("roleplay", settings.roleplay_service_url, "/export/attempt-rows", who)


def _auth() -> AuthClient:
    return AuthClient(settings.auth_url, settings.upstream_timeout, settings.auth_secret, settings.project_root,
                      TRANSPORTS.get("auth"))


async def store_skills(user_id: int, averages: dict) -> None:
    await _auth().store_skills(user_id, averages)


async def users() -> List[dict]:
    return await _auth().users()


async def learning(user_id: int) -> dict:
    """Videos the learner can play in their channel, and what they watched (the monolith's content)."""
    user = await _auth().user(user_id)
    channel = user.get("channel") or user.get("branch") or "HSBC"
    return (await _monolith().call("GET", f"/api/internal/users/{user_id}/learning", params={"channel": channel})).json()
