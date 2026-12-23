"""What the engine needs from other domains: users and teams (core-auth-service) and learning
assets (the monolith), through their internal routes."""
import logging
from typing import List, Optional

import httpx
from fastapi import HTTPException

from ..common.auth_client import AuthClient
from ..common.monolith import MonolithClient
from .config import settings

log = logging.getLogger(__name__)
# Tests point these at the apps in-process
transport: Optional[httpx.AsyncBaseTransport] = None
auth_transport: Optional[httpx.AsyncBaseTransport] = None


def _client() -> MonolithClient:
    """A client for the monolith's internal routes."""
    return MonolithClient(settings.monolith_url, settings.monolith_timeout, settings.auth_secret,
                          settings.project_root, transport)


def _auth() -> AuthClient:
    """A client for core-auth-service's internal routes."""
    return AuthClient(settings.auth_url, settings.monolith_timeout, settings.auth_secret, settings.project_root,
                      auth_transport)


async def resolve_learners(channel: Optional[str] = None, team_id: Optional[int] = None,
                           user_ids: Optional[List[int]] = None) -> List[int]:
    """Ask core-auth-service which active learners match a channel, team and/or user list."""
    return await _auth().resolve_learners(channel, team_id, user_ids)


async def videos_for_policy(policy_id: Optional[int]) -> List[dict]:
    """Return a policy's videos from the monolith ([] when there is no policy)."""
    if not policy_id:
        return []
    return (await _client().call("GET", f"/api/internal/policies/{policy_id}/videos")).json()


async def count_violation(user_id: int) -> Optional[int]:
    """users.cheat_count (core-auth-service), read by reports. Best effort; the proctor log is the record."""
    try:
        return await _auth().add_violation(user_id)
    except HTTPException as exc:
        log.warning("Could not update cheat_count for user %s: %s", user_id, exc.detail)
        return None
