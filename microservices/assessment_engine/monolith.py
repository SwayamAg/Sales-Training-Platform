"""What the engine needs from domains the monolith still owns (users, teams, learning assets),
read and updated through its /api/internal routes."""
import hashlib
import hmac
import logging
from typing import Dict, List, Optional

import httpx
from fastapi import HTTPException

from .config import settings

log = logging.getLogger(__name__)
# Tests point this at the monolith in-process
transport: Optional[httpx.AsyncBaseTransport] = None


def _headers() -> Dict[str, str]:
    secret = settings.auth_secret
    secret_file = settings.project_root / ".auth_secret"
    if not secret and secret_file.exists():
        secret = secret_file.read_text(encoding="utf-8").strip()
    if not secret:
        raise HTTPException(status_code=503, detail="No auth secret available to call the monolith")
    return {"X-Internal-Token": hmac.new(secret.encode(), b"internal-service-token", hashlib.sha256).hexdigest()}


async def _call(method: str, path: str, **kwargs) -> httpx.Response:
    try:
        async with httpx.AsyncClient(base_url=settings.monolith_url, timeout=settings.monolith_timeout,
                                     transport=transport) as client:
            response = await client.request(method, path, headers=_headers(), **kwargs)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Monolith unreachable: {exc}")
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = response.text[:200]
        raise HTTPException(status_code=response.status_code, detail=detail)
    return response


async def resolve_learners(channel: Optional[str] = None, team_id: Optional[int] = None,
                           user_ids: Optional[List[int]] = None) -> List[int]:
    """Active learners addressed by any mix of channel, team and explicit ids."""
    response = await _call("POST", "/api/internal/users/resolve",
                           json={"channel": channel, "team_id": team_id, "user_ids": user_ids or []})
    return response.json()["user_ids"]


async def videos_for_policy(policy_id: Optional[int]) -> List[dict]:
    if not policy_id:
        return []
    return (await _call("GET", f"/api/internal/policies/{policy_id}/videos")).json()


async def recompute_user_scores(user_id: int) -> None:
    """The user's average skill scores live on the monolith's users table; recompute after an attempt.
    Best effort: the attempt is already saved, and the next recompute catches up."""
    try:
        await _call("POST", f"/api/internal/users/{user_id}/recompute-scores")
    except HTTPException as exc:
        log.warning("Could not refresh skill averages for user %s: %s", user_id, exc.detail)


async def count_violation(user_id: int) -> Optional[int]:
    """users.cheat_count, still read by reports. Best effort; the proctor log is the record."""
    try:
        return (await _call("POST", f"/api/internal/users/{user_id}/violation")).json()["cheat_count"]
    except HTTPException as exc:
        log.warning("Could not update cheat_count for user %s: %s", user_id, exc.detail)
        return None
