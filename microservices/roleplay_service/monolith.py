"""Users and teams (core-auth-service) and policies (the monolith), read through their internal routes."""
from typing import List, Optional

import httpx

from ..common.auth_client import AuthClient
from ..common.monolith import MonolithClient
from .config import settings

# Tests point these at the apps in-process
transport: Optional[httpx.AsyncBaseTransport] = None
auth_transport: Optional[httpx.AsyncBaseTransport] = None


def client() -> MonolithClient:
    """A client for the monolith's internal routes."""
    return MonolithClient(settings.monolith_url, settings.monolith_timeout, settings.auth_secret,
                          settings.project_root, transport)


async def policy_titles() -> List[str]:
    """The titles of every policy in the monolith."""
    return [p["title"] for p in (await client().call("GET", "/api/internal/policies")).json()]


def auth() -> AuthClient:
    """A client for core-auth-service's internal routes."""
    return AuthClient(settings.auth_url, settings.monolith_timeout, settings.auth_secret, settings.project_root,
                      auth_transport)
