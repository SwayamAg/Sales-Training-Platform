"""mcq-gen-service (port 8003): generates questions from policy documents and keeps the question bank.

Only other services call it, with the service token.
"""
from typing import Literal, Optional

from fastapi import FastAPI, Header, HTTPException, Query, status

from ..common.service_auth import require_service_token
from . import llm
from .config import settings
from ..grounding.facts import extract_facts
from .generator import generate
from .legacy_import import import_legacy
from .questions import normalize_question, to_legacy
from .retrieval import UpstreamError, fetch_document, pdf_service_healthy
from .schemas import (
    BulkDeleteRequest,
    CopyRequest,
    BulkUpdateRequest,
    GenerateRequest,
    GenerateResponse,
    HealthResponse,
    LegacyImportRequest,
    LegacyImportResponse,
    Question,
    QuestionCreate,
    QuestionListResponse,
    QuestionLookupRequest,
    QuestionUpdate,
    StatusUpdate,
    TopicsResponse,
)
from .storage import QuestionStorage

app = FastAPI(
    title="Sales Training Platform - MCQ Generation Microservice",
    description="Grounded question generation (RAG over pdf-service chunks with an offline template engine) "
                "and the normalized question bank",
    version="1.0.0"
)

# Behind the gateway: no browser calls this service, so no CORS; callers need the service token (SEC-13)
require_service_token(app)


def _not_found(question_id: str) -> HTTPException:
    """The 404 error for an unknown question id."""
    return HTTPException(status_code=404, detail=f"Question '{question_id}' not found.")


async def _load_document(document_id: str):
    """Fetch a document and its chunks from pdf-service, passing on its errors."""
    try:
        return await fetch_document(document_id)
    except UpstreamError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Service health, upstream pdf-service reachability and LLM configuration."""
    return HealthResponse(
        service=settings.service_name,
        status="healthy",
        pdf_service_reachable=await pdf_service_healthy(),
        llm_enabled=settings.llm_enabled,
        llm_mode=settings.ollama_mode,
        question_count=QuestionStorage.count(),
    )


@app.get("/documents/{document_id}/topics", response_model=TopicsResponse)
async def document_topics(document_id: str):
    """Topics a document can be examined on: policy concepts with facts, and its section headings.

    Seeds a curriculum derived from the document itself instead of the monolith's hardcoded chapters."""
    meta, chunks = await _load_document(document_id)
    concepts: dict = {}
    for fact in extract_facts(chunks):
        entry = concepts.setdefault(fact.topic, {"topic": fact.topic, "fact_count": 0, "pages": set()})
        entry["fact_count"] += 1
        entry["pages"].add(fact.page_number)
    sections: dict = {}
    for chunk in chunks:
        heading = chunk.get("section_heading") or "General"
        entry = sections.setdefault(heading, {"heading": heading, "chunk_count": 0, "pages": set()})
        entry["chunk_count"] += 1
        entry["pages"].add(chunk["page_number"])
    as_list = lambda d: [{**v, "pages": sorted(v["pages"])} for v in d.values()]
    return TopicsResponse(document_id=document_id, title=meta.get("title") or "", concepts=as_list(concepts),
                          sections=as_list(sections))


@app.post("/questions/generate", response_model=GenerateResponse, status_code=status.HTTP_201_CREATED)
async def generate_questions(payload: GenerateRequest, x_user_id: Optional[str] = Header(None)):
    """Generate grounded questions for a document and store them as 'Needs Review'."""
    meta, chunks = await _load_document(payload.document_id)
    if not chunks:
        raise HTTPException(status_code=422, detail="The document has no extracted text to generate questions from.")
    try:
        questions, engine_used, warnings, skipped = await generate(
            payload, meta, chunks, QuestionStorage.fingerprints_for_document(payload.document_id))
    except llm.LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"The AI service is unavailable: {exc}. "
                                                    "Use engine 'auto' or 'template' to generate offline.")
    if not questions:
        raise HTTPException(status_code=422, detail=" ".join(warnings) or "No questions could be generated.")

    for q in questions:
        q.update(document_id=payload.document_id, channel=payload.channel, policy_id=payload.policy_id,
                 policy_title=payload.policy_title or meta.get("title"), status="Needs Review", created_by=x_user_id)
    stored = QuestionStorage.insert_many(questions)
    return GenerateResponse(document_id=payload.document_id, engine_used=engine_used, added=len(stored),
                            skipped_duplicates=skipped, warnings=warnings, questions=stored)


@app.get("/questions", response_model=QuestionListResponse)
async def list_questions(
    status_: Optional[str] = Query(None, alias="status"),
    channel: Optional[str] = None,
    document_id: Optional[str] = None,
    policy_id: Optional[int] = None,
    question_type: Optional[str] = None,
    difficulty: Optional[str] = None,
    topic: Optional[str] = None,
    source: Optional[str] = None,
    q: Optional[str] = Query(None, description="Search text in the question prompt"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    format: Literal["native", "legacy"] = Query("native", description="'legacy' returns the monolith's question JSON shape"),
):
    """Filter and page through the question bank."""
    if status_ and status_.lower() == "pending":
        status_ = "Needs Review"
    filters = {"status": status_, "channel": channel, "document_id": document_id, "policy_id": policy_id,
               "question_type": question_type, "difficulty": difficulty, "topic": topic, "source": source, "search": q}
    total, items = QuestionStorage.list(filters, limit=limit, offset=offset)
    if format == "legacy":
        items = [to_legacy(i) for i in items]
    return QuestionListResponse(total=total, limit=limit, offset=offset, items=items)


@app.post("/questions", response_model=Question, status_code=status.HTTP_201_CREATED)
async def create_question(payload: QuestionCreate, x_user_id: Optional[str] = Header(None)):
    """Add a hand-written question (approved on entry unless a status is given)."""
    try:
        q = normalize_question(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    q.update(source="manual", created_by=x_user_id)
    return QuestionStorage.insert_many([q])[0]


@app.post("/questions/copy", status_code=status.HTTP_201_CREATED)
async def copy_questions(payload: CopyRequest):
    """Copy questions into other channels, keeping their source passage, page and status. A channel that
    already holds a question is skipped. Returns the copies."""
    originals = QuestionStorage.get_many(payload.ids)
    copies = []
    for channel in dict.fromkeys(c.strip() for c in payload.channels if c.strip()):
        for q in originals:
            if q["channel"] != channel:
                copies.append({**q, "id": None, "legacy_qid": None, "channel": channel, "created_at": None})
    return {"items": QuestionStorage.insert_many(copies) if copies else []}


@app.post("/questions/lookup")
async def lookup_questions(payload: QuestionLookupRequest):
    """Fetch many questions by id or legacy qid, in the order asked; ids not found are listed in 'missing'."""
    items = QuestionStorage.get_many(payload.ids)
    found = {key for q in items for key in (q["id"], q.get("legacy_qid")) if key}
    if payload.format == "legacy":
        items = [to_legacy(q) for q in items]
    return {"items": items, "missing": [i for i in payload.ids if i not in found]}


@app.post("/questions/bulk-update")
async def bulk_update_questions(payload: BulkUpdateRequest):
    """Approve / reject / re-channel many questions at once."""
    if not (payload.status or payload.channel):
        raise HTTPException(status_code=400, detail="Nothing to update: give a status or a channel.")
    return {"ok": True, "updated": QuestionStorage.bulk_update(payload.ids, payload.status, payload.channel)}


@app.post("/questions/delete-bulk")
async def delete_questions_bulk(payload: BulkDeleteRequest):
    """Delete several questions and return how many were deleted."""
    return {"ok": True, "deleted": QuestionStorage.delete_many(payload.ids)}


@app.get("/questions/{question_id}", response_model=Question)
async def get_question(question_id: str):
    """Fetch one question by its id or its legacy monolith qid (e.g. '52_0')."""
    question = QuestionStorage.get(question_id)
    if not question:
        raise _not_found(question_id)
    return question


@app.patch("/questions/{question_id}", response_model=Question)
async def update_question(question_id: str, payload: QuestionUpdate):
    """Edit a question; MCQ answers must still match an option."""
    current = QuestionStorage.get(question_id)
    if not current:
        raise _not_found(question_id)
    changes = payload.model_dump(exclude_none=True)
    try:
        merged = normalize_question({**current, **changes})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    derived = {k: merged[k] for k in ("prompt", "options", "answer", "correct_index", "rubric", "ideal_answer", "marks", "topic")}
    return QuestionStorage.update(current["id"], {**changes, **derived})


@app.patch("/questions/{question_id}/status", response_model=Question)
async def set_question_status(question_id: str, payload: StatusUpdate):
    """Approve or reject a question."""
    updated = QuestionStorage.update(question_id, {"status": payload.status})
    if not updated:
        raise _not_found(question_id)
    return updated


@app.delete("/questions/{question_id}")
async def delete_question(question_id: str):
    """Delete one question (404 if not found)."""
    if not QuestionStorage.delete_many([question_id]):
        raise _not_found(question_id)
    return {"status": "deleted", "id": question_id}


@app.post("/admin/import-legacy", response_model=LegacyImportResponse)
async def import_legacy_questions(payload: LegacyImportRequest):
    """Copy the monolith's JSON question banks (training.db) into this service. Safe to re-run."""
    db_path = settings.legacy_db_path
    if payload.db_path:  # a caller-supplied path may only point inside the project
        db_path = (settings.project_root / payload.db_path).resolve()
        if not db_path.is_relative_to(settings.project_root.resolve()):
            raise HTTPException(status_code=400, detail="db_path must point inside the project directory.")
    try:
        return import_legacy(db_path, skip_placeholders=payload.skip_placeholders, dry_run=payload.dry_run)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
