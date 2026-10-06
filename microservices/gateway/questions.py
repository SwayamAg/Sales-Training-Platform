"""Question bank routes, now served by mcq-gen-service in the monolith's legacy JSON shapes.

The frontend reads the bank from /api/bootstrap (question_bank assets whose body is a
JSON list), so bootstrap is aggregated here: the monolith's answer with the bank
bodies replaced by mcq-gen-service's questions."""
import json
import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .context import ctx
from .documents import ensure_document, policy_info
from .identity import identify, require_admin, user_headers
from .upstreams import call, check, detail_of

log = logging.getLogger(__name__)
router = APIRouter()

DIFFICULTIES = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}
STATUS = {"approved": "Approved", "rejected": "Rejected"}


class GenerateBatch(BaseModel):
    policy_id: int
    channel: str
    count: int = Field(5, ge=1, le=30)
    types: List[str] = ["MCQ"]
    difficulty: str = "Medium"
    instructions: str = ""


class AddQuestion(BaseModel):
    policy_id: int
    channel: str
    question: Dict[str, Any]


class ReviewItem(BaseModel):
    qid: str
    review_status: str = "Approved"


class Review(BaseModel):
    items: List[ReviewItem]


class BulkUpdate(BaseModel):
    qids: List[str]
    channel: Optional[str] = None
    review_status: Optional[str] = None


class BulkDelete(BaseModel):
    qids: List[str]


def _status(value: Optional[str]) -> Optional[str]:
    return STATUS.get(str(value).lower(), "Needs Review") if value else None


def _native_type(q: Dict[str, Any]) -> str:
    if q.get("format") == "TrueFalse":
        return "TrueFalse"
    kind = str(q.get("question_type") or q.get("type") or "")
    if kind.upper() == "MCQ":
        return "MCQ"
    return "Short Answer" if kind.lower() == "short answer" else "Scenario"


async def _legacy(ids: List[str]) -> Dict[str, Any]:
    response = await call(ctx.ups.mcq, "POST", "/questions/lookup", json={"ids": ids, "format": "legacy"})
    return response.json()


async def _all_legacy_questions() -> List[Dict[str, Any]]:
    items, offset = [], 0
    while True:
        page = (await call(ctx.ups.mcq, "GET", "/questions", params={"format": "legacy", "limit": 500, "offset": offset})).json()
        items.extend(page["items"])
        offset += page["limit"]
        if offset >= page["total"]:
            return items


# ── Bootstrap aggregation ────────────────────────────────────────────────────
@router.get("/api/bootstrap")
async def bootstrap(request: Request):
    identity = await identify(request)
    response = check(await ctx.ups.monolith.get("/api/bootstrap", headers={"Authorization": request.headers.get("authorization", "")}))
    data = response.json()
    assets = data.get("assets", [])
    banks = [a for a in assets if a.get("asset_type") == "question_bank"]

    if identity.get("role") != "admin":
        # Learners never need the bank, and it holds every answer (BUG-09)
        for bank in banks:
            bank["body"] = "[]"
        return data

    try:
        questions = await _all_legacy_questions()
    except HTTPException as exc:
        log.error("Question bank unavailable for bootstrap: %s", exc.detail)
        for bank in banks:
            bank["body"] = "[]"
        data["question_bank_unavailable"] = exc.detail
        return data

    titles = {p["id"]: p.get("title") for p in data.get("policies", [])}
    grouped: Dict[int, List[dict]] = defaultdict(list)
    for q in questions:
        pid = q.get("policy_id") or 0
        if q.get("policy_title") in (None, "", "General") and pid in titles:
            q["policy_title"] = titles[pid]
        grouped[pid].append(q)
    for bank in banks:
        bank["body"] = json.dumps(grouped.pop(bank.get("policy_id") or 0, []))
    for pid, qs in grouped.items():  # policies with questions but no monolith bank asset yet
        assets.append({"id": -100000 - pid, "policy_id": pid or None, "asset_type": "question_bank",
                       "chapter": "Question Bank", "title": f"{titles.get(pid, 'General')} — Question Bank",
                       "status": "Active", "body": json.dumps(qs)})
    return data


# ── Question bank ────────────────────────────────────────────────────────────
@router.get("/api/question-bank")
async def question_bank(request: Request, policy_id: Optional[int] = None, channel: Optional[str] = None):
    await require_admin(request)
    params = {"format": "legacy", "limit": 500}
    if policy_id is not None:
        params["policy_id"] = policy_id
    if channel:
        params["channel"] = channel
    page = (await call(ctx.ups.mcq, "GET", "/questions", params=params)).json()
    return {"total": page["total"], "questions": page["items"]}


@router.post("/api/questions/generate-batch")
async def generate_batch(payload: GenerateBatch, request: Request):
    identity = await require_admin(request)
    document_id, info = await ensure_document(payload.policy_id)
    generated = await call(ctx.ups.mcq, "POST", "/questions/generate", headers=user_headers(request, identity), json={
        "document_id": document_id, "channel": payload.channel, "count": payload.count,
        "types": [t for t in payload.types if t in ("MCQ", "TrueFalse", "Scenario")] or ["MCQ"],
        "difficulty": payload.difficulty if payload.difficulty in ("Easy", "Medium", "Hard", "Mixed") else "Medium",
        "instructions": payload.instructions, "engine": "auto",
        "policy_id": payload.policy_id, "policy_title": info["title"]})
    result = generated.json()
    legacy = (await _legacy([q["id"] for q in result["questions"]]))["items"]
    return {"ok": True, "added": result["added"], "questions": legacy, "engine_used": result["engine_used"],
            "warnings": result["warnings"]}


@router.post("/api/questions/add")
async def add_question(payload: AddQuestion, request: Request):
    identity = await require_admin(request)
    q = payload.question
    policy_id = payload.policy_id if payload.policy_id > 0 else None
    title = (await policy_info(policy_id))["title"] if policy_id else "General"
    created = await call(ctx.ups.mcq, "POST", "/questions", headers=user_headers(request, identity), json={
        "question_type": _native_type(q), "prompt": q.get("prompt") or "",
        "options": q.get("options") or [], "answer": q.get("answer") or q.get("correct_answer") or "",
        "rubric": q.get("rubric") or [], "ideal_answer": q.get("ideal_answer"), "explanation": q.get("explanation"),
        "topic": q.get("topic") or "General",
        "difficulty": DIFFICULTIES.get(str(q.get("difficulty") or "").lower(), "Medium"),
        "marks": q.get("marks"), "channel": payload.channel, "policy_id": policy_id, "policy_title": title,
        "status": _status(q.get("review_status")) or "Approved"})
    question = (await _legacy([created.json()["id"]]))["items"][0]
    return {"ok": True, "qid": question["qid"], "question": question}


@router.put("/api/questions/{qid}")
async def update_question(qid: str, request: Request):
    await require_admin(request)
    changes = await request.json()
    native = {k: v for k, v in changes.items()
              if k in ("prompt", "options", "answer", "explanation", "rubric", "marks", "channel", "topic", "ideal_answer")}
    if changes.get("difficulty"):
        native["difficulty"] = DIFFICULTIES.get(str(changes["difficulty"]).lower(), "Medium")
    if changes.get("review_status"):
        native["status"] = _status(changes["review_status"])
    updated = await call(ctx.ups.mcq, "PATCH", f"/questions/{qid}", json=native)
    question = (await _legacy([updated.json()["id"]]))["items"][0]
    return {"ok": True, "question": question}


@router.post("/api/question-bank/review")
async def review(payload: Review, request: Request):
    await require_admin(request)
    by_status: Dict[str, List[str]] = defaultdict(list)
    for item in payload.items:
        by_status[_status(item.review_status)].append(item.qid)
    updated = 0
    for status, ids in by_status.items():
        updated += (await call(ctx.ups.mcq, "POST", "/questions/bulk-update", json={"ids": ids, "status": status})).json()["updated"]
    return {"ok": True, "updated": updated}


@router.post("/api/question-bank/bulk-update")
async def bulk_update(payload: BulkUpdate, request: Request):
    await require_admin(request)
    if not (payload.channel or payload.review_status):
        raise HTTPException(status_code=400, detail="Nothing to update")
    if not payload.qids:
        return {"ok": True, "updated": 0}
    response = await call(ctx.ups.mcq, "POST", "/questions/bulk-update", json={
        "ids": payload.qids, "channel": payload.channel, "status": _status(payload.review_status)})
    return {"ok": True, "updated": response.json()["updated"]}


@router.post("/api/question-bank/delete-bulk")
async def delete_bulk(payload: BulkDelete, request: Request):
    await require_admin(request)
    if not payload.qids:
        return {"ok": True, "deleted": 0}
    response = await call(ctx.ups.mcq, "POST", "/questions/delete-bulk", json={"ids": payload.qids})
    return {"ok": True, "deleted": response.json()["deleted"]}


# ── Test composition ─────────────────────────────────────────────────────────
@router.post("/api/tests/compose")
async def compose(request: Request):
    """The monolith still owns tests; the gateway resolves the questions in mcq-gen-service for it."""
    await require_admin(request)
    body = await request.json()
    body.pop("questions", None)  # only the gateway may supply these
    qids = [str(q) for q in body.get("qids") or []]
    if qids:
        found = await _legacy(qids)
        if found["missing"]:
            raise HTTPException(status_code=404, detail=f"Questions not found: {', '.join(found['missing'][:5])}")
        body["questions"] = found["items"]
    response = await ctx.ups.monolith.post("/api/tests/compose", json=body,
                                           headers={"Authorization": request.headers.get("authorization", "")})
    if response.status_code >= 400:
        return JSONResponse(status_code=response.status_code, content={"detail": detail_of(response)})
    return JSONResponse(status_code=response.status_code, content=response.json())
