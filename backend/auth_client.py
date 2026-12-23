"""Calls from this service to core-auth-service, which owns users and teams."""
import httpx
from fastapi import HTTPException

from .auth import INTERNAL_TOKEN
from .config import get_settings

# Tests point this at core-auth-service in-process (a sync transport)
transport = None


def resolve_learners(channel, team_id, user_ids) -> list[int]:
    """Ask core-auth-service which active learners match a channel, team and/or user list.

    Answers 502 when the service is unreachable or fails.
    """
    try:
        with httpx.Client(base_url=get_settings().core_auth_url, timeout=10, transport=transport) as client:
            response = client.post("/internal/users/resolve", headers={"X-Internal-Token": INTERNAL_TOKEN},
                                   json={"channel": channel, "team_id": team_id, "user_ids": user_ids})
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"core-auth-service unreachable: {exc}")
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"core-auth-service answered {response.status_code}")
    return response.json()["user_ids"]
