"""GET /api/bootstrap: the frontend's start-up data, assembled from every owner.

The monolith returns documents, policies, assets and video progress; core-auth-service adds
users, teams and channels; assessment-engine adds tests and test attempts; roleplay-service adds leads, call attempts and
the admin lead table; mcq-gen-service fills the question banks. Shapes are unchanged.
Learners get only their own records (BUG-09), and a service that is down empties its own
section instead of failing the whole start-up."""
import asyncio
import logging
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, Request

from .context import ctx
from .identity import identify, user_headers
from .questions import fill_question_banks
from .upstreams import check, detail_of

log = logging.getLogger(__name__)
router = APIRouter()


async def _get(client, path: str, headers: Dict[str, str]) -> Any:
    """GET a path from a service and return its JSON, raising its error as an HTTPException."""
    response = await client.get(path, headers=headers)
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=detail_of(response))
    return response.json()


def policy_names(test: dict, titles: Dict[int, str]) -> str:
    """As the monolith labelled tests: the policies of their questions, else the test's own policy."""
    ids = test.pop("question_policy_ids", [])
    if len(ids) > 1:
        names = [titles[p] for p in ids if p in titles]
        return ", ".join(names) if names else "Multiple Policies"
    if test.get("policy_id"):
        return titles.get(test["policy_id"]) or "—"
    return "—"


@router.get("/api/bootstrap")
async def bootstrap(request: Request):
    """Return everything the UI needs on first load, gathered from all services in parallel.

    A service that does not answer is listed under 'unavailable' and its part is left empty,
    so the page still loads.
    """
    identity = await identify(request)
    is_admin = identity.get("role") == "admin"
    headers = user_headers(request, identity)
    data = check(await ctx.ups.monolith.get("/api/bootstrap", headers=headers)).json()

    parts = {
        "people": (ctx.ups.auth, "/export/bootstrap"),
        "tests": (ctx.ups.assessment, "/export/tests"),
        "test_attempts": (ctx.ups.assessment, "/export/attempt-rows"),
        "call_attempts": (ctx.ups.roleplay, "/export/attempt-rows"),
        "leads": (ctx.ups.roleplay, "/export/leads"),
    }
    if is_admin:
        parts["lead_admin"] = (ctx.ups.roleplay, "/admin/leads/summary")
    results = await asyncio.gather(*(_get(client, path, headers) for client, path in parts.values()), return_exceptions=True)
    got: Dict[str, List[dict]] = {}
    for name, result in zip(parts, results):
        if isinstance(result, Exception):
            detail = getattr(result, "detail", None) or str(result) or result.__class__.__name__
            log.error("Bootstrap: %s unavailable: %s", name, detail)
            data.setdefault("unavailable", {})[name] = detail
            result = {} if name == "people" else []
        got[name] = result

    people = got["people"]
    data["users"], data["teams"], data["channels"] = people.get("users", []), people.get("teams", []), people.get("channels", [])
    titles = {p["id"]: p.get("title") for p in data.get("policies", [])}
    for test in got["tests"]:
        test["policy_names"] = policy_names(test, titles)
    data["assessments"] = got["tests"]
    # newest first across both services, as the monolith's single table listed them
    data["attempts"] = sorted(got["test_attempts"] + got["call_attempts"],
                              key=lambda a: (a.get("created_at") or "", a.get("id") or 0), reverse=True)
    data["leads"] = got["leads"]
    data["lead_admin"] = got.get("lead_admin", [])

    if not is_admin:  # core-auth-service already returns only the learner themselves
        me = identity["id"]
        data["user_progress"] = [p for p in data.get("user_progress", []) if p.get("user_id") == me]
    await fill_question_banks(data, is_admin)
    return data
