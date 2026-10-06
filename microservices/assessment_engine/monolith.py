"""What the engine needs from domains the monolith still owns (users, teams, learning assets),
read and updated through its /api/internal routes."""
import logging
from typing import List, Optional

import httpx
from fastapi import HTTPException

from ..common.monolith import MonolithClient
from .config import settings

log = logging.getLogger(__name__)
# Tests point this at the monolith in-process
transport: Optional[httpx.AsyncBaseTransport] = None


def _client() -> MonolithClient:
    return MonolithClient(settings.monolith_url, settings.monolith_timeout, settings.auth_secret,
                          settings.project_root, transport)


async def resolve_learners(channel: Optional[str] = None, team_id: Optional[int] = None,
                           user_ids: Optional[List[int]] = None) -> List[int]:
    return await _client().resolve_learners(channel, team_id, user_ids)


async def videos_for_policy(policy_id: Optional[int]) -> List[dict]:
    if not policy_id:
        return []
    return (await _client().call("GET", f"/api/internal/policies/{policy_id}/videos")).json()


async def recompute_user_scores(user_id: int) -> None:
    await _client().recompute_user_scores(user_id)


async def count_violation(user_id: int) -> Optional[int]:
    """users.cheat_count, still read by reports. Best effort; the proctor log is the record."""
    try:
        return (await _client().call("POST", f"/api/internal/users/{user_id}/violation")).json()["cheat_count"]
    except HTTPException as exc:
        log.warning("Could not update cheat_count for user %s: %s", user_id, exc.detail)
        return None
