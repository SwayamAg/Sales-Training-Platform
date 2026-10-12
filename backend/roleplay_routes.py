"""API endpoints for AI Insurance Sales Roleplay.

Endpoints:
- GET /api/roleplay/scenarios: List available customer roleplay scenarios
- GET /api/roleplay/scenarios/{id}: Scenario details
- POST /api/roleplay/sessions: Start new roleplay session
- POST /api/roleplay/sessions/{id}/message: Send trainee message and get customer AI response
- POST /api/roleplay/sessions/{id}/end: End session and execute 3 sequential evaluations
- GET /api/roleplay/sessions/{id}/report: Get evaluation report
- GET /api/roleplay/attempts: List previous attempts with score comparison
- GET /api/roleplay/documents: List RAG indexed product documents
- POST /api/roleplay/documents/ingest: Ingest an insurance PDF into local vector store
- GET /api/roleplay/health: Health check for Ollama and active model
"""
from datetime import datetime
import json
import logging
from pathlib import Path
import shutil
import time
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .config import get_settings
from .database import get_db
from .llm_provider import get_llm_provider
from .models import (
    RoleplayScenario, RoleplaySession, RoleplayMessage, RoleplayEvaluation,
    Attempt, User
)
from .rag import get_rag_service
from .roleplay_engine import get_roleplay_engine, seed_scenarios

logger = logging.getLogger("roleplay_routes")
router = APIRouter(prefix="/api/roleplay", tags=["roleplay"])


# ─── SCHEMAS ──────────────────────────────────────────────────────────────────

class StartSessionRequest(BaseModel):
    scenario_id: int
    user_id: Optional[int] = None


class SendMessageRequest(BaseModel):
    content: str = Field(..., min_length=1)


class EndSessionRequest(BaseModel):
    duration_seconds: Optional[int] = None


# ─── ENDPOINTS ────────────────────────────────────────────────────────────────

@router.get("/health")
async def roleplay_health() -> dict[str, Any]:
    provider = get_llm_provider()
    check = await provider.health_check()
    rag = get_rag_service()
    return {
        "ok": check.get("ok", False),
        "llm_provider": provider.provider_name,
        "active_model": provider.active_model,
        "ollama_status": check,
        "indexed_chunks_count": len(rag.chunks),
    }


@router.get("/scenarios")
def list_scenarios(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    # Seed default scenarios if empty
    if db.query(RoleplayScenario).count() == 0:
        seed_scenarios(db)

    scenarios = db.query(RoleplayScenario).all()
    results = []
    for s in scenarios:
        results.append({
            "id": s.id,
            "title": s.title,
            "category": s.category,
            "difficulty": s.difficulty,
            "customer_name": s.customer_name,
            "customer_age": s.customer_age,
            "customer_occupation": s.customer_occupation,
            "customer_location": s.customer_location,
            "family_profile": s.family_profile,
            "annual_income": s.annual_income,
            "monthly_budget": s.monthly_budget,
            "existing_coverage": s.existing_coverage,
            "financial_goals": s.financial_goals,
            "concerns": s.concerns,
            "objections": json.loads(s.objections_json or "[]"),
            "learning_objectives": json.loads(s.learning_objectives_json or "[]"),
            "initial_message": s.initial_message,
        })
    return results


@router.get("/scenarios/{scenario_id}")
def get_scenario(scenario_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    s = db.get(RoleplayScenario, scenario_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return {
        "id": s.id,
        "title": s.title,
        "category": s.category,
        "difficulty": s.difficulty,
        "customer_name": s.customer_name,
        "customer_age": s.customer_age,
        "customer_occupation": s.customer_occupation,
        "customer_location": s.customer_location,
        "family_profile": s.family_profile,
        "annual_income": s.annual_income,
        "monthly_budget": s.monthly_budget,
        "existing_coverage": s.existing_coverage,
        "financial_goals": s.financial_goals,
        "concerns": s.concerns,
        "objections": json.loads(s.objections_json or "[]"),
        "learning_objectives": json.loads(s.learning_objectives_json or "[]"),
        "initial_message": s.initial_message,
    }


@router.post("/sessions")
def start_session(payload: StartSessionRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    scenario = db.get(RoleplayScenario, payload.scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")

    user_id = payload.user_id
    if not user_id:
        user = getattr(request.state, "user", None)
        user_id = user.id if user else 1

    session = RoleplaySession(
        user_id=user_id,
        scenario_id=scenario.id,
        status="in_progress",
        duration_seconds=0,
        turn_count=0,
        created_at=datetime.utcnow(),
    )
    db.add(session)
    db.flush()

    # Add customer's initial greeting
    init_msg = RoleplayMessage(
        session_id=session.id,
        role="customer",
        content=scenario.initial_message,
        order_index=0,
        created_at=datetime.utcnow(),
    )
    db.add(init_msg)
    db.commit()

    return {
        "session_id": session.id,
        "scenario": {
            "id": scenario.id,
            "title": scenario.title,
            "customer_name": scenario.customer_name,
            "customer_age": scenario.customer_age,
            "customer_occupation": scenario.customer_occupation,
            "customer_location": scenario.customer_location,
            "family_profile": scenario.family_profile,
            "annual_income": scenario.annual_income,
            "monthly_budget": scenario.monthly_budget,
            "existing_coverage": scenario.existing_coverage,
            "financial_goals": scenario.financial_goals,
            "concerns": scenario.concerns,
            "objections": json.loads(scenario.objections_json or "[]"),
            "learning_objectives": json.loads(scenario.learning_objectives_json or "[]"),
        },
        "initial_message": scenario.initial_message,
    }


@router.post("/sessions/{session_id}/message")
async def send_message(session_id: int, payload: SendMessageRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    session = db.get(RoleplaySession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status != "in_progress":
        raise HTTPException(status_code=400, detail="Session is already finished")

    # Record trainee message
    next_index = session.turn_count * 2 + 1
    trainee_msg = RoleplayMessage(
        session_id=session.id,
        role="trainee",
        content=payload.content.strip(),
        order_index=next_index,
        created_at=datetime.utcnow(),
    )
    db.add(trainee_msg)
    db.flush()

    # Load complete history for persona simulation
    msgs = (
        db.query(RoleplayMessage)
        .filter(RoleplayMessage.session_id == session.id)
        .order_by(RoleplayMessage.order_index)
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in msgs]

    engine = get_roleplay_engine()
    t0 = time.time()
    customer_reply = await engine.get_customer_response(session.scenario, history)
    inference_time = round(time.time() - t0, 2)

    # Record customer message
    cust_msg = RoleplayMessage(
        session_id=session.id,
        role="customer",
        content=customer_reply,
        order_index=next_index + 1,
        created_at=datetime.utcnow(),
    )
    db.add(cust_msg)
    session.turn_count += 1
    db.commit()

    return {
        "reply": customer_reply,
        "role": "customer",
        "turn": session.turn_count,
        "inference_latency_seconds": inference_time,
    }


@router.post("/sessions/{session_id}/end")
async def end_session(session_id: int, payload: EndSessionRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    session = db.get(RoleplaySession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session.status = "completed"
    session.ended_at = datetime.utcnow()
    if payload.duration_seconds is not None:
        session.duration_seconds = payload.duration_seconds
    elif session.created_at:
        session.duration_seconds = max(10, int((session.ended_at - session.created_at).total_seconds()))

    msgs = (
        db.query(RoleplayMessage)
        .filter(RoleplayMessage.session_id == session.id)
        .order_by(RoleplayMessage.order_index)
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in msgs]

    # Run sequential evaluation
    engine = get_roleplay_engine()
    t0 = time.time()
    eval_res = await engine.evaluate_session(session.scenario, history)
    eval_latency = round(time.time() - t0, 2)

    # Save RoleplayEvaluation
    evaluation = db.query(RoleplayEvaluation).filter(RoleplayEvaluation.session_id == session.id).first()
    if not evaluation:
        evaluation = RoleplayEvaluation(session_id=session.id, user_id=session.user_id)
        db.add(evaluation)

    evaluation.overall_score = eval_res["overall_score"]
    evaluation.empathy_score = eval_res["empathy_score"]
    evaluation.persuasion_score = eval_res["persuasion_score"]
    evaluation.product_knowledge_score = eval_res["product_knowledge_score"]
    evaluation.empathy_breakdown_json = json.dumps(eval_res["empathy_breakdown"])
    evaluation.persuasion_breakdown_json = json.dumps(eval_res["persuasion_breakdown"])
    evaluation.product_breakdown_json = json.dumps(eval_res["product_breakdown"])
    evaluation.strengths_json = json.dumps(eval_res["strengths"])
    evaluation.improvements_json = json.dumps(eval_res["improvements"])
    evaluation.missed_opportunities_json = json.dumps(eval_res["missed_opportunities"])
    evaluation.verified_claims_json = json.dumps(eval_res["verified_claims"])
    evaluation.incorrect_claims_json = json.dumps(eval_res["incorrect_claims"])
    evaluation.unverified_claims_json = json.dumps(eval_res["unverified_claims"])
    evaluation.critical_misinformation_flag = 1 if eval_res["critical_misinformation_flag"] else 0
    evaluation.suggested_responses_json = json.dumps(eval_res["suggested_responses"])
    evaluation.coach_feedback = eval_res["coach_feedback"]
    db.flush()

    # Also sync into Attempt table for user average statistics and backward compatibility
    attempt = Attempt(
        user_id=session.user_id,
        assessment_id=session.scenario_id,
        attempt_type="roleplay_scenario",
        score_percent=eval_res["overall_score"],
        product_knowledge_score=eval_res["product_knowledge_score"],
        empathy_score=eval_res["empathy_score"],
        persuasion_score=eval_res["persuasion_score"],
        earned_marks=eval_res["overall_score"],
        max_marks=100,
        duration_seconds=session.duration_seconds,
        answers_json=json.dumps(history),
        ai_feedback=json.dumps(eval_res),
    )
    db.add(attempt)

    # Update User rolling averages
    user = db.get(User, session.user_id)
    if user:
        all_attempts = db.query(Attempt).filter(
            Attempt.user_id == user.id,
            Attempt.attempt_type.in_(["roleplay_scenario", "lead_roleplay"]),
        ).all()
        if all_attempts:
            user.empathy_score = sum(a.empathy_score or 0 for a in all_attempts) / len(all_attempts)
            user.persuasion_score = sum(a.persuasion_score or 0 for a in all_attempts) / len(all_attempts)
            user.product_knowledge_score = sum(a.product_knowledge_score or 0 for a in all_attempts) / len(all_attempts)

    db.commit()

    return {
        "session_id": session.id,
        "duration_seconds": session.duration_seconds,
        "evaluation_latency_seconds": eval_latency,
        "report": {
            **eval_res,
            "session_id": session.id,
            "scenario_title": session.scenario.title,
            "customer_name": session.scenario.customer_name,
            "duration_seconds": session.duration_seconds,
            "transcript": history,
        },
    }


def is_evaluation_reliable(ev: RoleplayEvaluation) -> bool:
    if not ev:
        return False
    # Check if session was produced under buggy fallback repeating "Completed evaluation across standardized metrics."
    if "Completed evaluation across standardized metrics. Completed evaluation across standardized metrics" in (ev.coach_feedback or ""):
        return False
    # Check if breakdown contains uncalibrated default fallback strings
    if "Standard performance observed on this criterion." in (ev.empathy_breakdown_json or ""):
        return False
    return True


@router.get("/sessions/{session_id}/report")
def get_report(session_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    session = db.get(RoleplaySession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    evaluation = session.evaluation
    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation report not found for this session")

    msgs = (
        db.query(RoleplayMessage)
        .filter(RoleplayMessage.session_id == session.id)
        .order_by(RoleplayMessage.order_index)
        .all()
    )
    transcript = [{"role": m.role, "content": m.content, "time": m.created_at.isoformat()} for m in msgs]

    return {
        "session_id": session.id,
        "scenario_id": session.scenario_id,
        "scenario_title": session.scenario.title,
        "customer_name": session.scenario.customer_name,
        "status": session.status,
        "duration_seconds": session.duration_seconds,
        "created_at": session.created_at.isoformat(),
        "overall_score": evaluation.overall_score,
        "empathy_score": evaluation.empathy_score,
        "persuasion_score": evaluation.persuasion_score,
        "product_knowledge_score": evaluation.product_knowledge_score,
        "empathy_breakdown": json.loads(evaluation.empathy_breakdown_json or "{}"),
        "persuasion_breakdown": json.loads(evaluation.persuasion_breakdown_json or "{}"),
        "product_breakdown": json.loads(evaluation.product_breakdown_json or "{}"),
        "strengths": json.loads(evaluation.strengths_json or "[]"),
        "improvements": json.loads(evaluation.improvements_json or "[]"),
        "missed_opportunities": json.loads(evaluation.missed_opportunities_json or "[]"),
        "verified_claims": json.loads(evaluation.verified_claims_json or "[]"),
        "incorrect_claims": json.loads(evaluation.incorrect_claims_json or "[]"),
        "unverified_claims": json.loads(evaluation.unverified_claims_json or "[]"),
        "critical_misinformation_flag": bool(evaluation.critical_misinformation_flag),
        "suggested_responses": json.loads(evaluation.suggested_responses_json or "[]"),
        "coach_feedback": evaluation.coach_feedback,
        "evaluation_reliable": is_evaluation_reliable(evaluation),
        "transcript": transcript,
    }


@router.get("/attempts")
def list_attempts(request: Request, user_id: Optional[int] = None, scenario_id: Optional[int] = None, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    uid = user_id
    if not uid:
        u = getattr(request.state, "user", None)
        uid = u.id if u else 1

    query = db.query(RoleplaySession).filter(
        RoleplaySession.user_id == uid,
        RoleplaySession.status == "completed",
    )
    if scenario_id:
        query = query.filter(RoleplaySession.scenario_id == scenario_id)

    sessions = query.order_by(RoleplaySession.created_at.desc()).all()
    results = []
    for s in sessions:
        ev = s.evaluation
        if not ev:
            continue
        results.append({
            "session_id": s.id,
            "scenario_id": s.scenario_id,
            "scenario_title": s.scenario.title if s.scenario else "Practice Roleplay",
            "customer_name": s.scenario.customer_name if s.scenario else "Customer",
            "created_at": s.created_at.isoformat(),
            "duration_seconds": s.duration_seconds,
            "overall_score": ev.overall_score,
            "empathy_score": ev.empathy_score,
            "persuasion_score": ev.persuasion_score,
            "product_knowledge_score": ev.product_knowledge_score,
            "critical_misinformation_flag": bool(ev.critical_misinformation_flag),
            "evaluation_reliable": is_evaluation_reliable(ev),
        })
    return results


@router.get("/documents")
def list_documents() -> list[dict[str, Any]]:
    rag = get_rag_service()
    doc_summary: dict[str, int] = {}
    for c in rag.chunks:
        doc_summary[c.doc_name] = doc_summary.get(c.doc_name, 0) + 1

    return [
        {"doc_name": name, "chunk_count": count}
        for name, count in doc_summary.items()
    ]


@router.post("/documents/ingest")
async def ingest_document(file: UploadFile = File(...)) -> dict[str, Any]:
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF documents are supported for RAG ingestion.")

    settings = get_settings()
    upload_path = settings.upload_dir / file.filename
    with open(upload_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    rag = get_rag_service()
    new_chunks = rag.extract_text_from_pdf(upload_path, doc_name=file.filename)
    if not new_chunks:
        raise HTTPException(status_code=400, detail="Could not extract text from uploaded PDF.")

    # Rebuild index including the new file
    rag.build_or_load_index(force_rebuild=True)

    return {
        "ok": True,
        "filename": file.filename,
        "chunks_extracted": len(new_chunks),
        "total_index_size": len(rag.chunks),
    }
