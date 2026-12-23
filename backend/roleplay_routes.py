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
import os
from pathlib import Path
import re
import shutil
import time
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .config import get_settings
from .database import get_db
from .llm_provider import get_llm_provider
from .models import (
    RoleplayAssignment, RoleplayScenario, RoleplaySession, RoleplayMessage, RoleplayEvaluation
)
from .rag import get_rag_service
from .roleplay_engine import get_roleplay_engine, seed_scenarios

logger = logging.getLogger("roleplay_routes")
router = APIRouter(prefix="/api/roleplay", tags=["roleplay"])

# Scenario calls are graded by roleplay-service, with the same brochure-grounded scorecard as lead calls
ROLEPLAY_SERVICE_URL = os.getenv("ROLEPLAY_SERVICE_URL", "http://127.0.0.1:8006")
MIN_LEARNER_WORDS = int(os.getenv("ROLEPLAY_MIN_LEARNER_WORDS", "100"))


def learner_words(history: list[dict[str, str]]) -> int:
    """Words the trainee said (customer lines do not count): the same count as the call screen and roleplay-service."""
    return sum(len(re.findall(r"[\w'’]+", m["content"])) for m in history if m["role"] == "trainee")


async def _scorer(path: str, scenario: Any, history: list[dict[str, str]], timeout: float) -> httpx.Response:
    """Send a scenario's customer and the conversation to a roleplay-service scoring route."""
    from microservices.common.service_auth import internal_headers
    body = {
        "customer": {"name": scenario.customer_name, "age": scenario.customer_age,
                     "occupation": scenario.customer_occupation or "", "location": scenario.customer_location or "",
                     "gst_value": scenario.gst_value or 0, "vehicle_value": scenario.vehicle_value or 0,
                     "liabilities": scenario.liabilities or 0, "financial_goals": scenario.financial_goals or "",
                     "concerns": scenario.concerns or "", "category": scenario.category or ""},
        "message_history": [{"role": m["role"], "content": m["content"][:4000]} for m in history][-200:],
    }
    async with httpx.AsyncClient(base_url=ROLEPLAY_SERVICE_URL, timeout=timeout, headers=internal_headers()) as client:
        return await client.post(path, json=body)


async def brochure_notes(scenario: Any, history: list[dict[str, str]]) -> dict[str, Any]:
    """What the customer read in the policy brochure about the trainee's last line (empty if unavailable)."""
    try:
        res = await _scorer("/internal/scenario/notes", scenario, history, timeout=45.0)
        return res.json() if res.status_code == 200 else {}
    except Exception as exc:
        logger.warning("Brochure notes unavailable: %s", exc)
        return {}


def from_scorecard(data: dict[str, Any]) -> dict[str, Any]:
    """roleplay-service's scorecard in this engine's report shape (scores 0-100), with the scorecard itself."""
    card = data["scorecard"]
    claims = card["domain_knowledge"].get("claims") or []

    def labelled(label: str) -> list[dict[str, Any]]:
        """Return the claims with this label as {claim, evidence, page} items."""
        return [{"claim": c.get("quote", ""), "evidence": c.get("correct_fact", ""), "page": c.get("page")}
                for c in claims if c.get("label") == label]

    labels = {"persuasion": "Persuasion", "empathy": "Empathy", "domain_knowledge": "Domain knowledge"}
    return {
        "overall_score": round(card["overall"] * 10, 1),
        "empathy_score": data["empathy_score"],
        "persuasion_score": data["persuasion_score"],
        "product_knowledge_score": data["product_knowledge_score"],
        "empathy_breakdown": {}, "persuasion_breakdown": {}, "product_breakdown": {},
        "strengths": [f"{labels[a]}: {card[a]['reason']}" for a in labels if card[a]["score"] >= 7.5],
        "improvements": [f"{labels.get(c['aspect'], c['aspect'])}: {c['what_went_wrong']}" for c in card["coaching"]],
        "missed_opportunities": [c["practise"] for c in card["coaching"] if c.get("practise")],
        "verified_claims": labelled("supported"),
        "incorrect_claims": labelled("contradicted"),
        "unverified_claims": labelled("unsupported"),
        "critical_misinformation_flag": any(f["severity"] == "high" for f in card["compliance_flags"]),
        "suggested_responses": data["suggested_responses"],
        "coach_feedback": data["feedback"],
        "customer_verdict": data["customer_verdict"],
        "scored_by": data["scored_by"],
        "integrity_flag": data.get("integrity_flag"),
        "scorecard": card,
    }


# ─── SCHEMAS ──────────────────────────────────────────────────────────────────

class StartSessionRequest(BaseModel):
    """Request body for starting a roleplay session."""
    scenario_id: int
    user_id: Optional[int] = None


class SendMessageRequest(BaseModel):
    """The trainee's next line in a roleplay session."""
    content: str = Field(..., min_length=1)


class EndSessionRequest(BaseModel):
    """Request body for ending a roleplay session."""
    duration_seconds: Optional[int] = None


# ─── ENDPOINTS ────────────────────────────────────────────────────────────────

# ─── ROLEPLAY PATH: assignment and Beginner → Intermediate → Advanced ─────────
# Every learner has every scenario on their path; admins can also assign scenarios with a due date.
# A level opens once every scenario at the levels below is passed: overall 60/100 or more with no
# high-severity compliance flag, in any one scored call.
PASS_MARK = 60.0
LEVELS = ["Beginner", "Intermediate", "Advanced"]


def level_of(scenario: Any) -> str:
    """Return a scenario's difficulty level (the lowest level if it has an unknown one)."""
    return scenario.difficulty if scenario.difficulty in LEVELS else LEVELS[0]


def has_high_flag(ev: RoleplayEvaluation) -> bool:
    """True when an evaluation has a high-severity compliance flag or critical misinformation."""
    if ev.scorecard_json:
        try:
            card = json.loads(ev.scorecard_json)
            return any(f.get("severity") == "high" for f in card.get("compliance_flags") or [])
        except (ValueError, AttributeError):
            pass
    return bool(ev.critical_misinformation_flag)


def call_passed(ev: RoleplayEvaluation) -> bool:
    """True when a call scored at least the pass mark with no high-severity flag."""
    return (ev.overall_score or 0) >= PASS_MARK and not has_high_flag(ev)


def learner_path(db: Session, user_id: int) -> dict[str, Any]:
    """Return a learner's roleplay path: each level's scenarios, their status and what is unlocked.

    A level opens only when every scenario in the level below has been passed.
    """
    if db.query(RoleplayScenario).count() == 0:
        seed_scenarios(db)
    scenarios = sorted(db.query(RoleplayScenario).all(), key=lambda s: (LEVELS.index(level_of(s)), s.id))
    calls = (db.query(RoleplayEvaluation, RoleplaySession)
             .join(RoleplaySession, RoleplaySession.id == RoleplayEvaluation.session_id)
             .filter(RoleplaySession.user_id == user_id, RoleplaySession.status == "completed").all())
    assigned = {a.scenario_id: a for a in db.query(RoleplayAssignment).filter(RoleplayAssignment.user_id == user_id)}
    levels, open_ = [], True
    for level in LEVELS:
        items = []
        for s in (x for x in scenarios if level_of(x) == level):
            mine = [ev for ev, sess in calls if sess.scenario_id == s.id]
            passed = any(call_passed(ev) for ev in mine)
            a = assigned.get(s.id)
            items.append({
                "scenario_id": s.id, "customer_name": s.customer_name, "title": s.title, "level": level,
                "attempts": len(mine), "best_score": max((ev.overall_score or 0 for ev in mine), default=None),
                "passed": passed,
                "status": "passed" if passed else "locked" if not open_ else "attempted" if mine else "not_started",
                "assigned_by_trainer": bool(a), "assignment_id": a.id if a else None,
                "due_date": a.due_date.date().isoformat() if a and a.due_date else None,
                "overdue": bool(a and a.due_date and not passed and a.due_date.date() < datetime.utcnow().date()),
            })
        complete = all(i["passed"] for i in items)
        levels.append({"level": level, "unlocked": open_, "complete": complete, "scenarios": items})
        open_ = open_ and complete
    current = next((lv["level"] for lv in levels if lv["unlocked"] and not lv["complete"]), None)
    return {"pass_mark": PASS_MARK, "levels": levels, "current_level": current,
            "passed": sum(i["passed"] for lv in levels for i in lv["scenarios"]),
            "total": sum(len(lv["scenarios"]) for lv in levels)}


def scenario_unlocked(db: Session, user_id: int, scenario: Any) -> Optional[str]:
    """None when the learner may start the scenario, else why not."""
    path = learner_path(db, user_id)
    level = next(lv for lv in path["levels"] if lv["level"] == level_of(scenario))
    if level["unlocked"]:
        return None
    below = LEVELS[LEVELS.index(level["level"]) - 1]
    return f"{level['level']} roleplays open once you pass every {below} roleplay ({PASS_MARK:g}/100 or more, no high-severity compliance flag)."


class AssignRoleplay(BaseModel):
    """Request body for assigning roleplay scenarios to learners, a team or a channel."""
    scenario_ids: list[int] = Field(..., min_length=1, max_length=50)
    user_ids: list[int] = Field(default_factory=list, max_length=2000)
    team_id: Optional[int] = None
    channel: Optional[str] = None  # "All": every active learner
    due_date: Optional[str] = None  # YYYY-MM-DD


async def resolve_learners(payload: AssignRoleplay) -> list[int]:
    """Active learners for the audience, from core-auth-service (users and teams live there)."""
    from microservices.common.auth_client import AuthClient
    client = AuthClient(os.environ.get("AUTH_SERVICE_URL", "http://127.0.0.1:8001"), 15.0,
                        os.environ.get("TRAINING_AUTH_SECRET", ""), Path(__file__).resolve().parents[1])
    if payload.channel == "All":
        return [u["id"] for u in await client.users() if u.get("role") == "sales" and u.get("active") == 1]
    return await client.resolve_learners(payload.channel, payload.team_id, payload.user_ids)


@router.get("/my-path")
def my_path(request: Request, user_id: Optional[int] = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    """The learner's roleplay path: levels, which are open, each scenario's status and any trainer assignment."""
    who = getattr(request.state, "user_id", None)
    target = user_id if (getattr(request.state, "role", "") == "admin" and user_id) else who
    if not target:
        raise HTTPException(status_code=400, detail="No learner given")
    return learner_path(db, target)


@router.get("/progress")
def roleplay_progress(user_ids: str = "", db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """Admin: each listed learner's roleplay path (comma-separated ids; users live in core-auth-service)."""
    ids = [int(x) for x in user_ids.split(",") if x.strip().isdigit()][:2000]
    return [{"user_id": uid, **learner_path(db, uid)} for uid in ids]


@router.get("/assignments")
def roleplay_assignments(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """Admin: every trainer assignment with the learner's progress on that scenario."""
    rows = []
    for a in db.query(RoleplayAssignment).order_by(RoleplayAssignment.created_at.desc()).all():
        item = next((i for lv in learner_path(db, a.user_id)["levels"] for i in lv["scenarios"]
                     if i["scenario_id"] == a.scenario_id), {})
        rows.append({"id": a.id, "scenario_id": a.scenario_id, "user_id": a.user_id, "trainer_id": a.trainer_id,
                     "due_date": a.due_date.date().isoformat() if a.due_date else None,
                     "assigned_at": a.created_at.isoformat() if a.created_at else None,
                     "status": item.get("status"), "best_score": item.get("best_score"), "overdue": item.get("overdue")})
    return rows


@router.post("/assignments")
async def assign_roleplay(payload: AssignRoleplay, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Admin: assign scenarios to learners (a channel, a team, chosen staff or everyone). Re-assigning updates the due date."""
    due = None
    if payload.due_date:
        try:
            due = datetime.strptime(payload.due_date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400, detail="Due date must be YYYY-MM-DD")
    found = {s.id for s in db.query(RoleplayScenario).filter(RoleplayScenario.id.in_(payload.scenario_ids))}
    missing = set(payload.scenario_ids) - found
    if missing:
        raise HTTPException(status_code=404, detail=f"Scenario not found: {sorted(missing)}")
    try:
        user_ids = await resolve_learners(payload)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not look up the learners: {exc}")
    if not user_ids:
        raise HTTPException(status_code=400, detail="No active learners match this assignment")
    created = updated = 0
    for sid in payload.scenario_ids:
        for uid in user_ids:
            a = db.query(RoleplayAssignment).filter_by(scenario_id=sid, user_id=uid).first()
            if a:
                a.due_date = due
                updated += 1
            else:
                db.add(RoleplayAssignment(scenario_id=sid, user_id=uid, due_date=due,
                                          trainer_id=getattr(request.state, "user_id", None), created_at=datetime.utcnow()))
                created += 1
    db.commit()
    return {"ok": True, "learners": len(user_ids), "created": created, "updated": updated}


@router.delete("/assignments/{assignment_id}")
def unassign_roleplay(assignment_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Remove a roleplay assignment."""
    a = db.get(RoleplayAssignment, assignment_id)
    if not a:
        raise HTTPException(status_code=404, detail="Assignment not found")
    db.delete(a)
    db.commit()
    return {"ok": True}


@router.get("/health")
async def roleplay_health() -> dict[str, Any]:
    """Health of the roleplay engine: the AI model and how many document chunks are indexed."""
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
    """List the roleplay scenarios, adding the default ones if there are none."""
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
            "annual_income": s.annual_income,
            "gst_value": s.gst_value or 0,
            "vehicle_value": s.vehicle_value or 0,
            "liabilities": s.liabilities or 0,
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
    """Return one roleplay scenario (404 if not found)."""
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
        "annual_income": s.annual_income,
        "gst_value": s.gst_value or 0,
        "vehicle_value": s.vehicle_value or 0,
        "liabilities": s.liabilities or 0,
        "existing_coverage": s.existing_coverage,
        "financial_goals": s.financial_goals,
        "concerns": s.concerns,
        "objections": json.loads(s.objections_json or "[]"),
        "learning_objectives": json.loads(s.learning_objectives_json or "[]"),
        "initial_message": s.initial_message,
    }


@router.post("/sessions")
def start_session(payload: StartSessionRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Start a roleplay session on a scenario.

    Learners start their own sessions, and only on unlocked scenarios; admins may start one for a learner.
    """
    scenario = db.get(RoleplayScenario, payload.scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")

    user = getattr(request.state, "user", None)
    is_admin = getattr(request.state, "role", "") == "admin"
    # learners always start their own session; admins may start one for a learner
    user_id = (payload.user_id if is_admin and payload.user_id else None) or (user.id if user else None) or payload.user_id or 1
    if not is_admin:
        blocked = scenario_unlocked(db, user_id, scenario)
        if blocked:
            raise HTTPException(status_code=403, detail=blocked)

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
            "annual_income": scenario.annual_income,
            "gst_value": scenario.gst_value or 0,
            "vehicle_value": scenario.vehicle_value or 0,
            "liabilities": scenario.liabilities or 0,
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
    #SAM
    """Save the trainee's line and return the simulated customer's reply."""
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
    brochure = await brochure_notes(session.scenario, history)  # the customer questions claims the brochure contradicts
    customer_reply = await engine.get_customer_response(session.scenario, history, brochure)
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
    """End a roleplay session, score it and save the evaluation."""
    session = db.get(RoleplaySession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status != "in_progress":
        raise HTTPException(status_code=400, detail="Session is already finished")

    msgs = (
        db.query(RoleplayMessage)
        .filter(RoleplayMessage.session_id == session.id)
        .order_by(RoleplayMessage.order_index)
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in msgs]
    words = learner_words(history)  # checked first: the call goes on until the trainee has said enough to grade
    if words < MIN_LEARNER_WORDS:
        raise HTTPException(status_code=400, detail=f"Say at least {MIN_LEARNER_WORDS} words before ending the call "
                                                    f"(you said {words}).")

    session.status = "completed"
    session.ended_at = datetime.utcnow()
    if payload.duration_seconds is not None:
        session.duration_seconds = payload.duration_seconds
    elif session.created_at:
        session.duration_seconds = max(10, int((session.ended_at - session.created_at).total_seconds()))

    # The grounded scorecard from roleplay-service; this engine's own evaluator only if that service is down
    t0 = time.time()
    try:
        res = await _scorer("/internal/scenario/score", session.scenario, history, timeout=900.0)
        if res.status_code != 200:
            raise RuntimeError(f"{res.status_code}: {res.text[:200]}")
        eval_res = from_scorecard(res.json())
    except Exception as exc:
        logger.warning("roleplay-service scorecard unavailable (%s); using the local evaluator", exc)
        eval_res = await get_roleplay_engine().evaluate_session(session.scenario, history)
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
    evaluation.scorecard_json = json.dumps(eval_res["scorecard"]) if eval_res.get("scorecard") else None
    db.flush()

    # Also sync into Attempt table for user average statistics if tables exist
    try:
        from microservices.core_auth_service.models import User as CoreUser
        from microservices.assessment_engine.models import Attempt as AEAttempt
        attempt = AEAttempt(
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
        with db.begin_nested():  # a savepoint: without an attempts table here, only this copy is skipped
            db.add(attempt)
            db.flush()
    except Exception as exc:
        logger.info("Roleplay attempt not copied to the attempts table: %s", str(exc).splitlines()[0])

    db.commit()
    from microservices.common import lead_matching  # roleplay-service re-runs performance-based lead assignment
    await lead_matching.results_changed(ROLEPLAY_SERVICE_URL, "a scored Roleplay call")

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


@router.post("/sessions/{session_id}/abandon")
def abandon_session(session_id: int, payload: EndSessionRequest, request: Request,
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    """The trainee left the call before saying enough to grade: close it without a score."""
    session = db.get(RoleplaySession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    caller = getattr(request.state, "user_id", None)
    if session.user_id and caller and caller != session.user_id and getattr(request.state, "role", "") != "admin":
        raise HTTPException(status_code=403, detail="Not your session")
    if session.status != "in_progress":
        raise HTTPException(status_code=400, detail="Session is already finished")
    session.status = "abandoned"
    session.ended_at = datetime.utcnow()
    if payload.duration_seconds is not None:
        session.duration_seconds = payload.duration_seconds
    db.commit()
    return {"session_id": session.id, "status": session.status, "scored": False}


def is_evaluation_reliable(ev: RoleplayEvaluation) -> bool:
    """False for evaluations produced by an old buggy fallback, which should not be shown as real scores."""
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
    """Return the evaluation report and transcript of a finished session."""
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
        "scorecard": json.loads(evaluation.scorecard_json) if evaluation.scorecard_json else None,
        "transcript": transcript,
    }


@router.get("/attempts")
def list_attempts(request: Request, user_id: Optional[int] = None, scenario_id: Optional[int] = None, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """List a learner's finished roleplay sessions, optionally for one scenario."""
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
    """List the documents indexed for roleplay, with their chunk counts."""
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
    """Upload a PDF and add it to the roleplay document index."""
    safe_filename = Path(file.filename).name
    if not safe_filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF documents are supported for RAG ingestion.")

    settings = get_settings()
    upload_path = settings.upload_dir / safe_filename
    with open(upload_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    rag = get_rag_service()
    new_chunks = rag.extract_text_from_pdf(upload_path, doc_name=safe_filename)
    if not new_chunks:
        raise HTTPException(status_code=400, detail="Could not extract text from uploaded PDF.")

    # Rebuild index including the new file
    rag.build_or_load_index(force_rebuild=True)

    return {
        "ok": True,
        "filename": safe_filename,
        "chunks_extracted": len(new_chunks),
        "total_index_size": len(rag.chunks),
    }
