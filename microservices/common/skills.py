"""Ask analytics-service to refresh a learner's skill averages after a new attempt.

The averages span test attempts (assessment-engine) and practice calls (roleplay-service), so
neither owner can compute them alone; analytics reads both and stores the result on the user
record in the monolith. Best effort: the attempt is already saved, and the next refresh catches up."""
import logging
from typing import Optional

import httpx

from .identity import Caller

log = logging.getLogger(__name__)
# Tests point this at analytics-service in-process
transport: Optional[httpx.AsyncBaseTransport] = None


async def refresh(analytics_url: str, user_id: int, who: Caller) -> None:
    """Ask analytics-service to recompute a user's skill scores.

    Failures are only logged, so a grading request never fails because of it.
    """
    headers = {"X-User-ID": str(who.id), "X-User-Role": who.role, "X-User-Channel": who.channel or ""}
    try:
        async with httpx.AsyncClient(base_url=analytics_url, timeout=30, transport=transport) as client:
            response = await client.post(f"/users/{user_id}/skills/refresh", headers=headers)
        if response.status_code >= 400:
            log.warning("Skill refresh for user %s failed: %s %s", user_id, response.status_code, response.text[:200])
    except httpx.HTTPError as exc:
        log.warning("Skill refresh for user %s: analytics-service unreachable: %s", user_id, exc)
