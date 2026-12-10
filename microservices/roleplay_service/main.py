"""roleplay-service: the lead pool, the live practice call, its scorecard and the customer's voice.

Callers are identified by the gateway's X-User-* headers. Learners can only use leads
assigned to them; the monolith let anyone open any lead."""
from contextlib import asynccontextmanager
import json
import random
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..common import skills
from ..common.identity import Caller, admin, caller
from . import monolith
from .calls import customer_reply, guidance_from_cache, sales_guidance, score_call
from .config import settings
from .leads import CATEGORIES, give_leads, parse_lead_csv, plan_assignment
from .models import AssignmentRule, Attempt, Lead, get_db, init_db
from .schemas import (ApplyRules, AssignRequest, ChatRequest, EvaluateRequest, Invalidate, RuleIn, RuleOrder,
                      TTSRequest)
from .tts import speak

@asynccontextmanager
async def lifespan(_app: FastAPI):
    startup()
    yield


app = FastAPI(title="Sales Training Platform - Roleplay Service", version="1.0.0", lifespan=lifespan)


def startup() -> None:
    init_db()


def lead_dict(lead: Lead) -> dict:
    return {c.name: getattr(lead, c.name) for c in Lead.__table__.columns}


def _lead_for(db: Session, lead_id: int, who: Caller) -> Lead:
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    if not who.is_admin and lead.assigned_to_id != who.id:
        raise HTTPException(status_code=403, detail="This lead is not assigned to you")
    return lead


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1 FROM leads LIMIT 1"))
    return {"service": settings.service_name, "status": "healthy"}


# ── Lead pool ────────────────────────────────────────────────────────────────
@app.get("/leads/practice")
def practice_leads(count: int = 5, user_id: Optional[int] = None, who: Caller = Depends(caller),
                   db: Session = Depends(get_db)) -> List[dict]:
    """A learner's own leads (handed four from the pool the first time). Admins: anyone's, or a random sample."""
    target = user_id if who.is_admin else who.id
    if target is None:
        leads = db.query(Lead).all()
        return [lead_dict(l) for l in random.sample(leads, min(count, len(leads)))]
    leads = db.query(Lead).filter(Lead.assigned_to_id == target).all()
    if not leads and not who.is_admin and not db.query(AssignmentRule).filter(AssignmentRule.active.is_(True)).first():
        pool = db.query(Lead).filter(Lead.assigned_to_id.is_(None)).all()
        leads = random.sample(pool, min(4, len(pool)))
        for lead in leads:
            lead.assigned_to_id = target
        db.commit()
    return [lead_dict(l) for l in leads]


@app.post("/leads/assign")
async def assign_lead(payload: AssignRequest, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Move specific leads into one learner's practice queue."""
    lead_ids = payload.lead_ids or ([payload.lead_id] if payload.lead_id else [])
    if not lead_ids:
        raise HTTPException(status_code=400, detail="No lead selected")
    user_ids = await monolith.auth().resolve_learners(
        user_ids=([payload.user_id] if payload.user_id else []) + payload.user_ids)
    if len(user_ids) != 1:
        raise HTTPException(status_code=400, detail="Choose exactly one active learner")
    leads = db.query(Lead).filter(Lead.id.in_(lead_ids)).all()
    if not leads:
        raise HTTPException(status_code=404, detail="Lead not found")
    for lead in leads:
        lead.assigned_to_id = user_ids[0]
    db.commit()
    return {"ok": True, "assigned": len(leads)}


@app.post("/leads/bulk-assign")
async def bulk_assign(payload: AssignRequest, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Give every targeted learner each selected lead (pool leads move; assigned ones are copied)."""
    lead_ids = payload.lead_ids or ([payload.lead_id] if payload.lead_id else [])
    leads = db.query(Lead).filter(Lead.id.in_(lead_ids)).all() if lead_ids else []
    if not leads:
        raise HTTPException(status_code=404, detail="No leads found")
    user_ids = await monolith.auth().resolve_learners(
        payload.channel, payload.team_id, ([payload.user_id] if payload.user_id else []) + payload.user_ids)
    if not user_ids:
        raise HTTPException(status_code=400, detail="No active learners match this assignment")
    added = give_leads(db, leads, user_ids)
    db.commit()
    return {"status": "success", "assignments_created": added, "learners": len(user_ids)}


@app.post("/leads/bulk-upload")
async def bulk_upload(file: UploadFile = File(...), who: Caller = Depends(admin), db: Session = Depends(get_db)):
    leads, skipped = parse_lead_csv(await file.read(), settings.lead_upload_max_rows)
    db.add_all(leads)
    db.commit()
    result = {"status": "success", "leads_added": len(leads), "skipped": skipped}
    if leads and db.query(AssignmentRule).filter(AssignmentRule.active.is_(True)).first():
        try:
            result["auto_assigned"] = await apply_rules(db, dry_run=False)
        except HTTPException as exc:  # the upload stands; the leads wait in the pool
            result["auto_assigned"] = {"assigned": 0, "error": exc.detail}
    return result


# ── Assignment rules ─────────────────────────────────────────────────────────
def rule_dict(rule: AssignmentRule) -> dict:
    return {"id": rule.id, "name": rule.name, "position": rule.position, "active": bool(rule.active),
            "categories": json.loads(rule.categories or "[]"),
            "channel": rule.channel, "team_id": rule.team_id, "user_ids": json.loads(rule.user_ids or "[]"),
            "max_per_learner": rule.max_per_learner or 0}


def _ordered_rules(db: Session) -> List[AssignmentRule]:
    return db.query(AssignmentRule).order_by(AssignmentRule.position, AssignmentRule.id).all()


def _write_rule(rule: AssignmentRule, payload: RuleIn) -> None:
    bad = [c for c in payload.categories if c not in CATEGORIES]
    if bad:
        raise HTTPException(status_code=400, detail=f"Unknown segment: {', '.join(bad)}")
    if not (payload.channel or payload.team_id or payload.user_ids):
        raise HTTPException(status_code=400, detail="Choose who gets the leads: a channel, a sales campaign or staff")
    rule.name, rule.active, rule.max_per_learner = payload.name.strip(), payload.active, payload.max_per_learner
    rule.categories = json.dumps(payload.categories)
    # one audience per rule, as the assign drawer sends it
    rule.channel = payload.channel if payload.channel else None
    rule.team_id = payload.team_id if not payload.channel else None
    rule.user_ids = json.dumps(payload.user_ids if not (payload.channel or payload.team_id) else [])


async def apply_rules(db: Session, dry_run: bool) -> dict:
    """Hand every unassigned lead to a learner by the rules (see leads.plan_assignment)."""
    rules = [rule_dict(r) for r in _ordered_rules(db)]
    learners: Dict[int, List[int]] = {}
    try:
        for rule in rules:
            if rule["active"]:
                learners[rule["id"]] = sorted(await monolith.auth().resolve_learners(
                    rule["channel"], rule["team_id"], rule["user_ids"]))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not look up learners for the rules: {exc}")
    load: Dict[int, int] = {}
    for (user_id,) in db.query(Lead.assigned_to_id).filter(Lead.assigned_to_id.isnot(None)).all():
        load[user_id] = load.get(user_id, 0) + 1
    pool = db.query(Lead).filter(Lead.assigned_to_id.is_(None)).order_by(Lead.id).all()
    plan, report = plan_assignment(pool, rules, learners, load)
    if not dry_run:
        for lead, user_id in plan:
            lead.assigned_to_id = user_id
        db.commit()
    return {**report, "pool": len(pool), "dry_run": dry_run}


@app.get("/leads/rules")
def list_rules(who: Caller = Depends(admin), db: Session = Depends(get_db)):
    return {"rules": [rule_dict(r) for r in _ordered_rules(db)], "categories": CATEGORIES}


@app.post("/leads/rules")
def create_rule(payload: RuleIn, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    rule = AssignmentRule(position=(max((r.position for r in _ordered_rules(db)), default=-1) + 1))
    _write_rule(rule, payload)
    db.add(rule)
    db.commit()
    return rule_dict(rule)


@app.put("/leads/rules/{rule_id}")
def update_rule(rule_id: int, payload: RuleIn, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    rule = db.get(AssignmentRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    _write_rule(rule, payload)
    db.commit()
    return rule_dict(rule)


@app.delete("/leads/rules/{rule_id}")
def delete_rule(rule_id: int, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    rule = db.get(AssignmentRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    db.delete(rule)
    db.commit()
    return {"ok": True}


@app.post("/leads/rules/order")
def order_rules(payload: RuleOrder, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Rules are tried top to bottom; ids not listed keep their place after the listed ones."""
    rules = {r.id: r for r in _ordered_rules(db)}
    ids = [i for i in payload.ids if i in rules] + [i for i in rules if i not in payload.ids]
    for position, rule_id in enumerate(ids):
        rules[rule_id].position = position
    db.commit()
    return {"rules": [rule_dict(r) for r in _ordered_rules(db)]}


@app.post("/leads/rules/apply")
async def apply(payload: ApplyRules, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Hand out the unassigned leads by the rules now; dry_run reports what would happen."""
    return await apply_rules(db, payload.dry_run)


@app.post("/guidance/invalidate")
def invalidate_guidance(payload: Invalidate, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Policies changed: cached guidance may recommend stale products, so regenerate on next view."""
    cleared = db.query(Lead).filter(Lead.ai_guidance.isnot(None)).update({Lead.ai_guidance: None}, synchronize_session=False)
    db.commit()
    return {"ok": True, "cleared": cleared}


# ── The call ─────────────────────────────────────────────────────────────────
@app.get("/leads/{lead_id}/guidance")
async def guidance(lead_id: int, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    lead = _lead_for(db, lead_id, who)
    cached = guidance_from_cache(lead)
    if cached is None:
        cached = await sales_guidance(lead, await monolith.policy_titles())
        lead.ai_guidance = json.dumps(cached)
        db.commit()
    return {"lead": lead_dict(lead), "guidance": cached}


@app.post("/leads/{lead_id}/chat")
async def chat(lead_id: int, payload: ChatRequest, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    lead = _lead_for(db, lead_id, who)
    reply, source = await customer_reply(lead, [m.model_dump() for m in payload.message_history])
    return {"response": reply, "source": source}


@app.post("/leads/{lead_id}/evaluate")
async def evaluate(lead_id: int, payload: EvaluateRequest, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    user_id = (payload.user_id or who.id) if who.is_admin else who.id
    lead = _lead_for(db, lead_id, who)
    history = [m.model_dump() for m in payload.message_history]
    data = await score_call(lead, history)
    emp, pers, pk = data["empathy_score"], data["persuasion_score"], data["product_knowledge_score"]
    overall = round((emp + pers + pk) / 3, 2)
    db.add(Attempt(user_id=user_id, assessment_id=lead_id, attempt_type="lead_roleplay", score_percent=overall,
                   product_knowledge_score=pk, empathy_score=emp, persuasion_score=pers, earned_marks=overall,
                   max_marks=100, answers_json=json.dumps(history), ai_feedback=json.dumps(data),
                   created_at=datetime.utcnow()))
    db.commit()
    await skills.refresh(settings.analytics_url, user_id, who)
    return {
        "score_percent": overall, "empathy": emp, "persuasion": pers, "product_knowledge": pk,
        "feedback": data.get("feedback", "Average performance."),
        "customer_verdict": data.get("customer_verdict", "Will Not Buy"),
        "likelihood_percentage": data.get("likelihood_percentage", 0),
        "suggested_responses": data.get("suggested_responses", []),
        "highlights": data.get("highlights", {}),
        "scored_by": data.get("scored_by", "ai"),
        "integrity_flag": data.get("integrity_flag"),
    }


def row(obj) -> dict:
    """All columns, datetimes as UTC ISO with Z: the monolith's row_dict shape the frontend reads."""
    out = {}
    for c in obj.__table__.columns:
        value = getattr(obj, c.name)
        out[c.name] = value.isoformat() + "Z" if isinstance(value, datetime) else value
    return out


@app.get("/export/leads")
def export_leads(who: Caller = Depends(caller), db: Session = Depends(get_db)) -> List[dict]:
    """Leads, newest first (the bootstrap's 'leads'). Learners get only the leads assigned to them."""
    query = db.query(Lead)
    if not who.is_admin:
        query = query.filter(Lead.assigned_to_id == who.id)
    return [row(l) for l in query.order_by(Lead.id.desc()).limit(5000).all()]


@app.get("/export/attempt-rows")
def export_attempt_rows(who: Caller = Depends(caller), db: Session = Depends(get_db)) -> List[dict]:
    """Call attempts as full rows, newest first (merged into the bootstrap's 'attempts'). Learners: their own."""
    query = db.query(Attempt)
    if not who.is_admin:
        query = query.filter(Attempt.user_id == who.id)
    return [row(a) for a in query.order_by(Attempt.id.desc()).all()]


@app.get("/admin/leads/summary")
async def lead_summary(who: Caller = Depends(admin), db: Session = Depends(get_db)) -> List[dict]:
    """Every lead with its practice-quiz record (the bootstrap's 'lead_admin', moved from the monolith)."""
    names = {u["id"]: u["name"] for u in await monolith.auth().users()}
    by_lead: dict = {}
    for attempt in db.query(Attempt).filter(Attempt.attempt_type == "lead_practice").all():
        try:
            answers = json.loads(attempt.answers_json)
        except ValueError:
            answers = {}
        for lead_id in answers if isinstance(answers, dict) else []:
            by_lead.setdefault(str(lead_id), []).append(attempt)
    rows = []
    for lead in db.query(Lead).all():
        tries = by_lead.get(str(lead.id), [])
        top = max(tries, key=lambda a: a.score_percent, default=None)
        rows.append({**row(lead), "attempt_count": len(tries),
                     "top_scorer": names.get(top.user_id) if top else None,
                     "top_score": top.score_percent if top else None})
    return rows


@app.get("/export/attempts")
def export_attempts(user_id: Optional[int] = None, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """Practice-call scorecards for analytics-service. Learners get only their own."""
    if not who.is_admin:
        user_id = who.id
    query = db.query(Attempt).filter(Attempt.attempt_type == "lead_roleplay")
    if user_id is not None:
        query = query.filter(Attempt.user_id == user_id)
    rows = []
    for att in query.order_by(Attempt.id.desc()).all():
        try:
            feedback = json.loads(att.ai_feedback or "{}")
        except ValueError:
            feedback = {}
        feedback = feedback if isinstance(feedback, dict) else {}
        rows.append({"id": att.id, "user_id": att.user_id, "lead_id": att.assessment_id, "score_percent": att.score_percent,
                     "product_knowledge_score": att.product_knowledge_score, "persuasion_score": att.persuasion_score,
                     "empathy_score": att.empathy_score, "customer_verdict": feedback.get("customer_verdict", "—"),
                     "feedback": feedback.get("feedback", ""), "integrity_flag": feedback.get("integrity_flag"),
                     "created_at": att.created_at.isoformat() + "Z" if att.created_at else None})
    return rows


@app.post("/tts")
async def tts(payload: TTSRequest, who: Caller = Depends(caller)):
    if len(payload.text) > settings.tts_max_chars:
        raise HTTPException(status_code=413, detail=f"Text too long for one spoken line (max {settings.tts_max_chars} characters)")
    return {"audio_url": await speak(payload.text, payload.voice, settings.tts_timeout)}
