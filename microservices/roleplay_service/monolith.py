"""Users, teams and policies are still the monolith's; read through its /api/internal routes."""
from typing import List, Optional

import httpx

from ..common.monolith import MonolithClient
from .config import settings

# Tests point this at the monolith in-process
transport: Optional[httpx.AsyncBaseTransport] = None


def client() -> MonolithClient:
    return MonolithClient(settings.monolith_url, settings.monolith_timeout, settings.auth_secret,
                          settings.project_root, transport)


async def policy_titles() -> List[str]:
    return [p["title"] for p in (await client().call("GET", "/api/internal/policies")).json()]
