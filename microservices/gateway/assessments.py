"""Test routes, now served by assessment-engine.

Request and response bodies are unchanged; the gateway adds the caller's verified
identity headers and, for composition, the question snapshots from mcq-gen-service."""
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from .context import ctx
from .identity import identify, require_admin, user_headers
from .upstreams import call, detail_of

router = APIRouter()


async def _relay(request: Request, identity: dict, method: str, path: str, json: Optional[Any] = None,
                 params: Optional[Dict[str, Any]] = None) -> JSONResponse:
    """Send a request to assessment-engine as the given user and return its JSON answer.

    Answers 502 when the service cannot be reached; its own errors are passed through.
    """
    try:
        response = await ctx.ups.assessment.request(method, path, json=json, params=params,
                                                    headers=user_headers(request, identity))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"assessment-engine is unreachable: {exc}")
    if response.status_code >= 400:
        return JSONResponse(status_code=response.status_code, content={"detail": detail_of(response)})
    return JSONResponse(status_code=response.status_code, content=response.json())


async def _body(request: Request) -> Any:
    """Return the request's JSON body, or {} when it has none."""
    raw = await request.body()
    return await request.json() if raw else {}


# ── Admin ────────────────────────────────────────────────────────────────────
@router.post("/api/tests/compose")
async def compose(request: Request):
    """Create a test from chosen question ids (admins only).

    The gateway looks the questions up in the bank itself, so the client cannot supply its own.
    """
    identity = await require_admin(request)
    body = await _body(request)
    body.pop("questions", None)  # only the gateway supplies these
    qids = [str(q) for q in body.get("qids") or []]
    if qids:
        found = (await call(ctx.ups.mcq, "POST", "/questions/lookup", json={"ids": qids, "format": "legacy"})).json()
        if found["missing"]:
            raise HTTPException(status_code=404, detail=f"Questions not found: {', '.join(found['missing'][:5])}")
        body["questions"] = found["items"]
    return await _relay(request, identity, "POST", "/tests", json=body)


@router.put("/api/assessments/{assessment_id}/window")
async def window(assessment_id: int, request: Request):
    """Set the dates a test is open (admins only)."""
    return await _relay(request, await require_admin(request), "PUT", f"/assessments/{assessment_id}/window", json=await _body(request))


@router.put("/api/assessments/{assessment_id}/assign")
async def assign(assessment_id: int, request: Request):
    """Assign a test to users or teams (admins only)."""
    return await _relay(request, await require_admin(request), "PUT", f"/assessments/{assessment_id}/assign", json=await _body(request))


@router.post("/api/assessments/approve-bulk")
async def approve_bulk(request: Request):
    """Approve several tests at once (admins only)."""
    return await _relay(request, await require_admin(request), "POST", "/assessments/approve-bulk", json=await _body(request))


@router.post("/api/assessments/{assessment_id}/approve")
async def approve(assessment_id: int, request: Request):
    """Approve a test so learners can take it (admins only)."""
    return await _relay(request, await require_admin(request), "POST", f"/assessments/{assessment_id}/approve")


@router.delete("/api/assessments/{assessment_id}")
async def delete(assessment_id: int, request: Request):
    """Delete a test (admins only)."""
    return await _relay(request, await require_admin(request), "DELETE", f"/assessments/{assessment_id}")


@router.get("/api/questions")
async def test_questions(request: Request):
    """List the questions used in tests (admins only)."""
    return await _relay(request, await require_admin(request), "GET", "/questions")


@router.post("/api/questions/review")
async def review_test_questions(request: Request):
    """Set the review status of test questions (admins only)."""
    return await _relay(request, await require_admin(request), "POST", "/questions/review", json=await _body(request))


@router.get("/api/admin/proctor-events")
async def proctor_events(request: Request, user_id: Optional[int] = None, assessment_id: Optional[int] = None):
    """Server-side proctoring audit trail (new)."""
    params = {k: v for k, v in (("user_id", user_id), ("assessment_id", assessment_id)) if v is not None}
    return await _relay(request, await require_admin(request), "GET", "/proctor/events", params=params)


# ── Learner ──────────────────────────────────────────────────────────────────
@router.get("/api/assessments/{assessment_id}/questions")
async def paper(assessment_id: int, request: Request, user_id: int = 0):
    """Return a test paper for a learner to take."""
    return await _relay(request, await identify(request), "GET", f"/assessments/{assessment_id}/paper",
                        params={"user_id": user_id})


@router.post("/api/assessments/submit")
async def submit(request: Request):
    """Submit a learner's answers to a test for grading."""
    return await _relay(request, await identify(request), "POST", "/attempts", json=await _body(request))


@router.post("/api/users/{user_id}/violation")
async def violation(user_id: int, request: Request):
    """Record a proctoring event (tab switch, etc.) during a test.

    Learners can only report events for themselves.
    """
    identity = await identify(request)
    if identity.get("role") != "admin" and user_id != identity["id"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    body = await _body(request)
    event = {"event_type": body.get("event_type") or "violation", "assessment_id": body.get("assessment_id"),
             "details": body.get("details") or {}}
    return await _relay(request, identity, "POST", "/proctor/events", json=event)
