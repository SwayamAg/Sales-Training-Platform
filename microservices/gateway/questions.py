"""Question bank routes, now served by mcq-gen-service in the monolith's legacy JSON shapes.

The frontend reads the bank from /api/bootstrap (question_bank assets whose body is a JSON
list); bootstrap.py calls fill_question_banks to put mcq-gen-service's questions there."""
import json
import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .config import settings
from .context import ctx
from .documents import ensure_document, policy_info
from .identity import require_admin, user_headers
from .upstreams import call

log = logging.getLogger(__name__)
router = APIRouter()

DIFFICULTIES = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}
STATUS = {"approved": "Approved", "rejected": "Rejected"}


class GenerateBatch(BaseModel):
    """Request body for generating questions from a policy document for one or more channels."""
    policy_id: int
    channel: str = ""
    channels: List[str] = []  # one or more; each channel gets its own copy of every question (channel: one, older clients)
    count: int = Field(5, ge=1, le=30)
    types: List[str] = ["MCQ"]
    difficulty: str = "Medium"
    instructions: str = ""


class AddQuestion(BaseModel):
    """Request body for adding one question written by hand."""
    policy_id: int
    channel: str
    question: Dict[str, Any]


class ReviewItem(BaseModel):
    """One question and the review status to give it."""
    qid: str
    review_status: str = "Approved"


class Review(BaseModel):
    """Request body for setting the review status of several questions."""
    items: List[ReviewItem]


class BulkUpdate(BaseModel):
    """Request body for changing the channel or review status of several questions."""
    qids: List[str]
    channel: Optional[str] = None
    review_status: Optional[str] = None


class BulkDelete(BaseModel):
    """Request body for deleting several questions."""
    qids: List[str]


def _status(value: Optional[str]) -> Optional[str]:
    """Map a UI review status to mcq-gen-service's status (unknown values become 'Needs Review')."""
    return STATUS.get(str(value).lower(), "Needs Review") if value else None


def _native_type(q: Dict[str, Any]) -> str:
    """Map a UI question to mcq-gen-service's question type (MCQ, TrueFalse, Short Answer or Scenario)."""
    if q.get("format") == "TrueFalse":
        return "TrueFalse"
    kind = str(q.get("question_type") or q.get("type") or "")
    if kind.upper() == "MCQ":
        return "MCQ"
    if kind.replace(" ", "").replace("-", "").lower() in ("fillblank", "fillintheblank", "fillintheblanks"):
        return "FillBlank"
    return "Short Answer" if kind.lower() == "short answer" else "Scenario"


async def _legacy(ids: List[str]) -> Dict[str, Any]:
    """Look up questions by id in the UI's (legacy) format."""
    response = await call(ctx.ups.mcq, "POST", "/questions/lookup", json={"ids": ids, "format": "legacy"})
    return response.json()


async def _all_legacy_questions() -> List[Dict[str, Any]]:
    """Return every question in the bank in the UI's format, fetched 500 at a time."""
    items, offset = [], 0
    while True:
        page = (await call(ctx.ups.mcq, "GET", "/questions", params={"format": "legacy", "limit": 500, "offset": offset})).json()
        items.extend(page["items"])
        offset += page["limit"]
        if offset >= page["total"]:
            return items


# ── Question banks inside the bootstrap ──────────────────────────────────────
async def fill_question_banks(data: dict, is_admin: bool) -> None:
    """The frontend reads the bank from the bootstrap's question_bank assets: fill their bodies
    from mcq-gen-service. Learners get empty banks (the bank holds every answer, BUG-09)."""
    assets = data.get("assets", [])
    banks = [a for a in assets if a.get("asset_type") == "question_bank"]
    if not is_admin:
        for bank in banks:
            bank["body"] = "[]"
        return
    try:
        questions = await _all_legacy_questions()
    except HTTPException as exc:
        log.error("Question bank unavailable for bootstrap: %s", exc.detail)
        for bank in banks:
            bank["body"] = "[]"
        data.setdefault("unavailable", {})["question_bank"] = exc.detail
        data["question_bank_unavailable"] = exc.detail
        return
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


# ── Question bank ────────────────────────────────────────────────────────────
@router.get("/api/question-bank")
async def question_bank(request: Request, policy_id: Optional[int] = None, channel: Optional[str] = None):
    """List the question bank, optionally filtered by policy and channel (admins only)."""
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
    """Generate questions from a policy document (admins only).

    The model writes them once, for the first channel; the other channels get copies.
    """
    identity = await require_admin(request)
    channels = list(dict.fromkeys(c.strip() for c in (payload.channels or [payload.channel]) if c and c.strip()))
    if not channels:
        raise HTTPException(status_code=400, detail="Choose at least one channel")
    document_id, info = await ensure_document(payload.policy_id)
    # Generated once, for the first channel, then copied to the others (no extra model time)
    generated = await call(ctx.ups.mcq, "POST", "/questions/generate", headers=user_headers(request, identity),
                           timeout=settings.question_timeout, json={
        "document_id": document_id, "channel": channels[0], "count": payload.count,
        "types": [t for t in payload.types if t in ("MCQ", "TrueFalse", "FillBlank", "Scenario")] or ["MCQ"],
        "difficulty": payload.difficulty if payload.difficulty in ("Easy", "Medium", "Hard", "Mixed") else "Medium",
        "instructions": payload.instructions, "engine": "auto",
        "policy_id": payload.policy_id, "policy_title": info["title"]})
    result = generated.json()
    ids = [q["id"] for q in result["questions"]]
    if ids and len(channels) > 1:
        copied = (await call(ctx.ups.mcq, "POST", "/questions/copy", headers=user_headers(request, identity),
                             json={"ids": ids, "channels": channels[1:]})).json()["items"]
        ids += [q["id"] for q in copied]
    legacy = (await _legacy(ids))["items"] if ids else []
    return {"ok": True, "added": result["added"], "total": len(ids), "channels": channels, "questions": legacy,
            "engine_used": result["engine_used"], "warnings": result["warnings"]}


@router.post("/api/questions/add")
async def add_question(payload: AddQuestion, request: Request):
    """Add one question written by an admin and return it in the UI's format."""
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
    """Change a question's fields (only the editable ones are passed on)."""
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
    """Set the review status of several questions, 500 per call to mcq-gen-service."""
    await require_admin(request)
    by_status: Dict[str, List[str]] = defaultdict(list)
    for item in payload.items:
        by_status[_status(item.review_status)].append(item.qid)
    updated = 0
    for status, ids in by_status.items():
        for start in range(0, len(ids), 500):  # mcq-gen-service takes at most 500 ids a call ("Approve all")
            chunk = ids[start:start + 500]
            updated += (await call(ctx.ups.mcq, "POST", "/questions/bulk-update", json={"ids": chunk, "status": status})).json()["updated"]
    return {"ok": True, "updated": updated}


@router.post("/api/question-bank/bulk-update")
async def bulk_update(payload: BulkUpdate, request: Request):
    """Change the channel and/or review status of several questions."""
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
    """Delete several questions."""
    await require_admin(request)
    if not payload.qids:
        return {"ok": True, "deleted": 0}
    response = await call(ctx.ups.mcq, "POST", "/questions/delete-bulk", json={"ids": payload.qids})
    return {"ok": True, "deleted": response.json()["deleted"]}
