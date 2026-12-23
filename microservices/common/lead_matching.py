"""Tell roleplay-service a learner's results changed, so performance-based lead assignment runs again.

Best effort and quick: roleplay-service queues the run and answers at once; if it is down, the next
trigger (or the learner opening My Leads) catches up."""
import logging
from typing import Optional

import httpx

from .service_auth import internal_headers

log = logging.getLogger(__name__)
# Tests point this at roleplay-service in-process (or leave it None and the call fails quietly)
transport: Optional[httpx.AsyncBaseTransport] = None


async def results_changed(roleplay_url: str, reason: str) -> None:
    """Ask roleplay-service to re-run lead matching because results changed.

    Failures are only logged: lead matching must never break the request that triggered it.
    """
    try:
        async with httpx.AsyncClient(base_url=roleplay_url, timeout=5, transport=transport) as client:
            res = await client.post("/internal/leads/auto-assign", json={"reason": reason}, headers=internal_headers())
        if res.status_code >= 400:
            log.warning("Lead matching trigger (%s) refused: %s %s", reason, res.status_code, res.text[:200])
    except httpx.HTTPError as exc:
        log.warning("Lead matching trigger (%s): roleplay-service unreachable: %s", reason, exc)
