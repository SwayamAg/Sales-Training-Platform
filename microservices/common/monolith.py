"""Client for the monolith's service-only /api/internal routes (users, teams, policies, assets).

Authenticates with the service token derived from the shared auth secret (see backend/auth.py)."""
import hashlib
import hmac
import logging
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from fastapi import HTTPException

log = logging.getLogger(__name__)


class MonolithClient:
    def __init__(self, base_url: str, timeout: float, auth_secret: str, project_root: Path,
                 transport: Optional[httpx.AsyncBaseTransport] = None):
        self.base_url = base_url
        self.timeout = timeout
        self.auth_secret = auth_secret
        self.project_root = project_root
        self.transport = transport

    def headers(self) -> Dict[str, str]:
        secret = self.auth_secret
        secret_file = self.project_root / ".auth_secret"
        if not secret and secret_file.exists():
            secret = secret_file.read_text(encoding="utf-8").strip()
        if not secret:
            raise HTTPException(status_code=503, detail="No auth secret available to call the monolith")
        return {"X-Internal-Token": hmac.new(secret.encode(), b"internal-service-token", hashlib.sha256).hexdigest()}

    async def call(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """Request an internal route; upstream errors keep their status and message."""
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout, transport=self.transport) as client:
                response = await client.request(method, path, headers=self.headers(), **kwargs)
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"Monolith unreachable: {exc}")
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail")
            except ValueError:
                detail = response.text[:200]
            raise HTTPException(status_code=response.status_code, detail=detail)
        return response

    async def resolve_learners(self, channel: Optional[str] = None, team_id: Optional[int] = None,
                               user_ids: Optional[list] = None) -> list:
        """Active learners addressed by any mix of channel, team and explicit ids."""
        response = await self.call("POST", "/api/internal/users/resolve",
                                   json={"channel": channel, "team_id": team_id, "user_ids": user_ids or []})
        return response.json()["user_ids"]

    async def recompute_user_scores(self, user_id: int) -> None:
        """Best effort: the attempt is already saved, and the next recompute catches up."""
        try:
            await self.call("POST", f"/api/internal/users/{user_id}/recompute-scores")
        except HTTPException as exc:
            log.warning("Could not refresh skill averages for user %s: %s", user_id, exc.detail)
