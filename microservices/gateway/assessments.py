"""Test routes, now served by assessment-engine.

Request and response bodies are unchanged; the gateway adds the caller's verified
identity headers and, for composition, the question snapshots from mcq-gen-service."""
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from .config import settings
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


# ── Personal remedial lessons ────────────────────────────────────────────────
# Built from where the learner went wrong in one attempt (assessment-engine), written and drawn by
# video-gen-service, remembered here (Links.remedial_lessons) so reopening a result does not redo it.
async def _remedial_view(saved: Dict[str, Any]) -> Dict[str, Any]:
    view = {"attempt_id": saved["attempt_id"], "lesson": saved["lesson"], "video_status": "none", "video_url": None,
            "progress": None, "error": None}
    if saved.get("job_id"):
        try:
            job = (await call(ctx.ups.video, "GET", f"/jobs/{saved['job_id']}")).json()
        except HTTPException:
            job = {"status": "unknown"}
        view["video_status"] = job.get("status", "unknown")
        view["progress"] = job.get("progress")
        if job.get("status") == "succeeded":
            view["video_url"] = f"/generated/{saved['output_name']}"
        elif job.get("status") == "failed":
            view["error"] = job.get("error")
    return view


def _own(saved: Dict[str, Any], identity: dict) -> bool:
    return identity.get("role") == "admin" or int(saved["user_id"]) == int(identity["id"])


@router.get("/api/assessments/attempts/{attempt_id}/remedial")
async def remedial_status(attempt_id: int, request: Request):
    identity = await identify(request)
    saved = ctx.links.remedial(attempt_id)
    if not saved or not _own(saved, identity):
        raise HTTPException(status_code=404, detail="No remedial lesson for this attempt yet")
    return await _remedial_view(saved)


@router.post("/api/assessments/attempts/{attempt_id}/remedial")
async def remedial_create(attempt_id: int, request: Request):
    """The learner's own revision lesson for this attempt: what they got wrong, the rule again and how to
    say it to a customer. Returns the lesson at once; the video renders in the background."""
    identity = await identify(request)
    saved = ctx.links.remedial(attempt_id)
    if saved and _own(saved, identity):
        view = await _remedial_view(saved)
        if view["video_status"] not in ("failed", "cancelled", "unknown"):
            return view
    response = await ctx.ups.assessment.get(f"/attempts/{attempt_id}/mistakes", headers=user_headers(request, identity))
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=detail_of(response))
    brief = response.json()
    if not brief["mistakes"]:
        raise HTTPException(status_code=422, detail="Every question in this attempt was answered correctly: nothing to revise.")
    brief["learner_name"] = identity.get("name") or identity.get("full_name") or ""
    made = (await call(ctx.ups.video, "POST", "/remedial/lessons", json={"brief": brief, "engine": "auto"},
                       timeout=settings.question_timeout)).json()
    job = made.get("render") or {}
    ctx.links.save_remedial(attempt_id, brief["user_id"], job.get("job_id"), job.get("output_name"), made["lesson"])
    return await _remedial_view(ctx.links.remedial(attempt_id))
