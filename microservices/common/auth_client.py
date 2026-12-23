"""core-auth-service's internal routes: who the users are, which learners an assignment reaches,
and the per-user counters other services update."""
from typing import Dict, List, Optional

from .monolith import MonolithClient


class AuthClient(MonolithClient):
    """Client for core-auth-service's internal routes (users, skill scores, cheating violations)."""
    async def resolve_learners(self, channel: Optional[str] = None, team_id: Optional[int] = None,
                               user_ids: Optional[list] = None) -> List[int]:
        """Active users addressed by explicit ids, a team, and/or every learner of a channel."""
        response = await self.call("POST", "/internal/users/resolve",
                                   json={"channel": channel, "team_id": team_id, "user_ids": user_ids or []})
        return response.json()["user_ids"]

    async def users(self) -> List[dict]:
        """Return every user."""
        return (await self.call("GET", "/internal/users")).json()

    async def user(self, user_id: int) -> dict:
        """Return one user by id."""
        return (await self.call("GET", f"/internal/users/{user_id}")).json()

    async def store_skills(self, user_id: int, averages: Dict[str, float]) -> None:
        """Save a user's average skill scores."""
        await self.call("PUT", f"/internal/users/{user_id}/skills", json=averages)

    async def add_violation(self, user_id: int) -> int:
        """Record one proctoring violation for a user and return their new total."""
        return (await self.call("POST", f"/internal/users/{user_id}/violation")).json()["cheat_count"]
