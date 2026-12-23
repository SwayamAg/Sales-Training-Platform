"""Lead, live-call and call-voice routes, now served by roleplay-service; and the policy
routes, whose side effects in other services' data the gateway now triggers."""
import logging
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile

from .context import ctx
from .identity import identify, require_admin, user_headers
from .upstreams import detail_of

log = logging.getLogger(__name__)
router = APIRouter()


async def _relay(request: Request, identity: dict, method: str, path: str, **kwargs: Any) -> JSONResponse:
    """Send a request to roleplay-service as the given user and return its JSON answer.

    Answers 502 when the service cannot be reached; its own errors are passed through.
    """
    try:
        response = await ctx.ups.roleplay.request(method, path, headers=user_headers(request, identity), **kwargs)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"roleplay-service is unreachable: {exc}")
    if response.status_code >= 400:
        return JSONResponse(status_code=response.status_code, content={"detail": detail_of(response)})
    return JSONResponse(status_code=response.status_code, content=response.json())


async def _json(request: Request) -> Any:
    """Return the request's JSON body, or {} when it has none."""
    return await request.json() if await request.body() else {}


# ── Admin ────────────────────────────────────────────────────────────────────
@router.post("/api/leads/assign")
async def assign(request: Request):
    """Assign leads to a learner (admins only)."""
    return await _relay(request, await require_admin(request), "POST", "/leads/assign", json=await _json(request))


@router.post("/api/admin/leads/bulk-assign")
async def bulk_assign(request: Request):
    """Assign many leads at once (admins only)."""
    return await _relay(request, await require_admin(request), "POST", "/leads/bulk-assign", json=await _json(request))


@router.get("/api/admin/leads/template")
async def lead_template(request: Request):
    """Download the CSV template for uploading leads (admins only)."""
    return await _relay(request, await require_admin(request), "GET", "/leads/template")


@router.post("/api/admin/leads/bulk-upload")
async def bulk_upload(request: Request):
    """Upload a CSV of leads (admins only)."""
    identity = await require_admin(request)
    file = (await request.form()).get("file")
    if not isinstance(file, UploadFile):
        raise HTTPException(status_code=400, detail="Attach a CSV file")
    return await _relay(request, identity, "POST", "/leads/bulk-upload",
                        files={"file": (file.filename, await file.read(), file.content_type or "text/csv")})


@router.get("/api/admin/leads/rules")
async def list_rules(request: Request):
    """List the lead-assignment rules (admins only)."""
    return await _relay(request, await require_admin(request), "GET", "/leads/rules")


@router.post("/api/admin/leads/rules")
async def create_rule(request: Request):
    """Create a lead-assignment rule (admins only)."""
    return await _relay(request, await require_admin(request), "POST", "/leads/rules", json=await _json(request))


@router.post("/api/admin/leads/rules/order")
async def order_rules(request: Request):
    """Change the order in which lead-assignment rules are tried (admins only)."""
    return await _relay(request, await require_admin(request), "POST", "/leads/rules/order", json=await _json(request))


@router.post("/api/admin/leads/rules/apply")
async def apply_rules(request: Request):
    """Run the lead-assignment rules now (admins only)."""
    return await _relay(request, await require_admin(request), "POST", "/leads/rules/apply", json=await _json(request))


@router.put("/api/admin/leads/rules/{rule_id}")
async def update_rule(rule_id: int, request: Request):
    """Change a lead-assignment rule (admins only)."""
    return await _relay(request, await require_admin(request), "PUT", f"/leads/rules/{rule_id}", json=await _json(request))


@router.delete("/api/admin/leads/rules/{rule_id}")
async def delete_rule(rule_id: int, request: Request):
    """Delete a lead-assignment rule (admins only)."""
    return await _relay(request, await require_admin(request), "DELETE", f"/leads/rules/{rule_id}")


@router.get("/api/admin/leads/performance")
async def performance_preview(request: Request):
    """Preview which leads performance-based matching would give each learner (admins only)."""
    return await _relay(request, await require_admin(request), "GET", "/admin/leads/performance")


@router.post("/api/admin/leads/performance/apply")
async def performance_apply(request: Request):
    """Apply performance-based lead matching (admins only)."""
    return await _relay(request, await require_admin(request), "POST", "/admin/leads/performance/apply")


# ── Learner ──────────────────────────────────────────────────────────────────
@router.get("/api/leads/my-profile")
async def my_lead_profile(request: Request):
    """The signed-in learner's lead profile (which kinds of leads they get, and why)."""
    return await _relay(request, await identify(request), "GET", "/leads/my-profile")


@router.get("/api/leads/practice")
async def practice(request: Request, count: int = 5, user_id: Optional[int] = None):
    """Leads for a learner to practise calling."""
    params = {"count": count, **({"user_id": user_id} if user_id is not None else {})}
    return await _relay(request, await identify(request), "GET", "/leads/practice", params=params)


@router.get("/api/leads/{lead_id}/guidance")
async def guidance(lead_id: int, request: Request):
    """Pre-call guidance for a lead: the products to pitch and why."""
    return await _relay(request, await identify(request), "GET", f"/leads/{lead_id}/guidance")


@router.post("/api/leads/{lead_id}/chat")
async def chat(lead_id: int, request: Request):
    """Send the learner's line in a practice call and get the simulated customer's reply."""
    return await _relay(request, await identify(request), "POST", f"/leads/{lead_id}/chat", json=await _json(request))


@router.post("/api/leads/{lead_id}/evaluate")
async def evaluate(lead_id: int, request: Request):
    """Score a finished practice call."""
    return await _relay(request, await identify(request), "POST", f"/leads/{lead_id}/evaluate", json=await _json(request))


@router.post("/api/tts")
async def tts(request: Request):
    """Turn a customer line into speech for the live call."""
    return await _relay(request, await identify(request), "POST", "/tts", json=await _json(request))


# ── Policy changes: the monolith updates the policy, the owners clean up their own data ──
async def _policy_change(request: Request, method: str, policy_id: int, suffix: str = "",
                         retire_tests: bool = False) -> JSONResponse:
    """Change or delete a policy in the monolith, then tell the services that depend on it.

    Cached lead guidance is cleared; with retire_tests, the policy's tests are retired too.
    """
    identity = await require_admin(request)
    body = await request.body()
    response = await ctx.ups.monolith.request(method, f"/api/policies/{policy_id}{suffix}", content=body or None,
                                              headers={**user_headers(request, identity),
                                                       "Content-Type": request.headers.get("content-type", "application/json")})
    if response.status_code >= 400:
        return JSONResponse(status_code=response.status_code, content={"detail": detail_of(response)})
    # cached lead guidance may recommend a changed or deleted product
    follow_ups = [(ctx.ups.roleplay, "/guidance/invalidate", {"reason": f"policy {policy_id} changed"})]
    if retire_tests:
        follow_ups.append((ctx.ups.assessment, f"/policies/{policy_id}/retire", None))
    for client, path, payload in follow_ups:
        try:
            done = await client.post(path, json=payload, headers=user_headers(request, identity))
            if done.status_code >= 400:
                log.warning("Policy %s follow-up %s failed: %s", policy_id, path, detail_of(done))
        except Exception as exc:  # the policy change itself succeeded; report, don't undo
            log.warning("Policy %s follow-up %s unreachable: %s", policy_id, path, exc)
    return JSONResponse(status_code=response.status_code, content=response.json())


@router.put("/api/policies/{policy_id}")
async def update_policy(policy_id: int, request: Request):
    """Update a policy (admins only)."""
    return await _policy_change(request, "PUT", policy_id)


@router.post("/api/policies/{policy_id}/approve")
async def approve_policy(policy_id: int, request: Request):
    """Approve a policy (admins only)."""
    return await _policy_change(request, "POST", policy_id, "/approve")


@router.delete("/api/policies/{policy_id}")
async def delete_policy(policy_id: int, request: Request):
    """Delete a policy, retire its tests and forget the gateway's links to it (admins only)."""
    response = await _policy_change(request, "DELETE", policy_id, retire_tests=True)
    if response.status_code < 400:  # its generation run and brochure link must not carry over to a new policy
        ctx.links.forget_policy(policy_id)
    # FUTURE: questions (mcq-gen-service) and roleplay-service's policy_documents row are not removed either.
    # A policy "deleted" event that every service subscribes to would replace these one-off follow-ups.
    return response
