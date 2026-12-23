"""roleplay-service: the lead pool, the live practice call, its scorecard and the customer's voice.

Callers are identified by the gateway's X-User-* headers. Learners can only use leads
assigned to them; the monolith let anyone open any lead."""
from contextlib import asynccontextmanager
import asyncio
import json
import logging
import random
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import Body, Depends, FastAPI, File, HTTPException, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..common import skills
from ..common.identity import Caller, admin, caller
from . import monolith
from . import matching, policy_docs
from . import models as store
from .calls import CallTooShort, brochure_notes, customer_reply, guidance_from_cache, sales_guidance, score_call
from .claims import learner_word_count
from .config import settings
from .leads import WEALTH_SEGMENTS, CSV_COLUMNS, assessed_income, csv_template, give_leads, parse_lead_csv, plan_assignment
from .models import AssignmentRule, Lead, LeadCall, get_db, init_db
from .scenarios import as_lead
from .schemas import (ApplyRules, AssignRequest, ChatRequest, EvaluateRequest, Invalidate, RuleIn, RuleOrder,
                      ScenarioCall, TTSRequest)
from .tts import speak

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Run startup when the app starts."""
    startup()
    yield


log = logging.getLogger(__name__)

app = FastAPI(title="Sales Training Platform - Roleplay Service", version="1.0.0", lifespan=lifespan)


def startup() -> None:
    """Create the database (and copy the legacy leads and calls on first start)."""
    init_db()


async def _check_policy(policy_id: Optional[int]) -> None:
    """Refuse a policy id that does not exist (400)."""
    if policy_id and policy_id not in {p["id"] for p in await policy_docs.policies()}:
        raise HTTPException(status_code=400, detail=f"Policy {policy_id} does not exist")


def lead_aliases(data: dict) -> dict:
    """The lead's old field names next to the new ones, for clients written before the renames."""
    data["assigned_to_id"] = data.get("user_id")
    data["segment"] = data.get("profile_tag")
    data["category"] = data.get("wealth_segment")
    data["family_profile"] = data.get("occupation")
    return data


def lead_dict(lead: Lead) -> dict:
    """A lead as a dict for JSON, with old field names and its assessed income added."""
    data = lead_aliases({c.name: getattr(lead, c.name) for c in Lead.__table__.columns})
    data["assessed_income"] = assessed_income(data)
    return data


def _lead_for(db: Session, lead_id: int, who: Caller) -> Lead:
    """Return a lead the caller may use: admins any lead, learners only their own."""
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    if not who.is_admin and lead.user_id != who.id:
        raise HTTPException(status_code=403, detail="This lead is not assigned to you")
    return lead


@app.get("/health")
def health(db: Session = Depends(get_db)):
    """Health check that also confirms the database can be read."""
    db.execute(text("SELECT 1 FROM leads LIMIT 1"))
    return {"service": settings.service_name, "status": "healthy"}


# ── Lead pool ────────────────────────────────────────────────────────────────
@app.get("/leads/practice")
async def practice_leads(count: int = 5, user_id: Optional[int] = None, who: Caller = Depends(caller),
                   db: Session = Depends(get_db)) -> List[dict]:
    """A learner's own leads (handed four from the pool the first time). Admins: anyone's, or a random sample."""
    target = user_id if who.is_admin else who.id
    if target is None:
        leads = db.query(Lead).all()
        return [lead_dict(l) for l in random.sample(leads, min(count, len(leads)))]
    leads = db.query(Lead).filter(Lead.user_id == target).all()
    if not who.is_admin:
        # My Leads opens only after a passed assessment (the menu lock, enforced here too). A learner with no
        # leads yet gets matched now. If the results cannot be read, the learner keeps what they already have.
        try:
            mine = await matching.profiles(db, [target])
        except matching.ResultsUnavailable as exc:
            log.warning("My Leads for user %s: results unavailable, lock not checked: %s", target, exc)
            mine = []
        if mine and not mine[0].passed_assessment:
            raise HTTPException(status_code=403, detail="Pass an assessment to unlock My Leads")
        if mine and not leads and mine[0].eligible:
            try:
                await matching.run(db, dry_run=False, rules_plan=_rules_plan)
            except (matching.ResultsUnavailable, HTTPException) as exc:
                log.warning("Lead matching for user %s skipped: %s", target, getattr(exc, "detail", exc))
            leads = db.query(Lead).filter(Lead.user_id == target).all()
    return [lead_dict(l) for l in leads]


@app.post("/leads/assign")
async def assign_lead(payload: AssignRequest, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Move specific leads into one learner's practice queue."""
    lead_ids = payload.lead_ids or ([payload.lead_id] if payload.lead_id else [])
    if not lead_ids:
        raise HTTPException(status_code=400, detail="No lead selected")
    await _check_policy(payload.policy_id)
    user_ids = await monolith.auth().resolve_learners(
        user_ids=([payload.user_id] if payload.user_id else []) + payload.user_ids)
    if len(user_ids) != 1:
        raise HTTPException(status_code=400, detail="Choose exactly one active learner")
    leads = db.query(Lead).filter(Lead.id.in_(lead_ids)).all()
    if not leads:
        raise HTTPException(status_code=404, detail="Lead not found")
    for lead in leads:
        lead.user_id = user_ids[0]
        lead.assignment_reason = None  # assigned by hand, not by performance matching
        if payload.policy_id:
            lead.policy_id = payload.policy_id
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
    await _check_policy(payload.policy_id)
    if payload.policy_id:  # before copying, so learners' copies carry the product too
        for lead in leads:
            lead.policy_id = payload.policy_id
    added = give_leads(db, leads, user_ids)
    db.commit()
    return {"status": "success", "assignments_created": added, "learners": len(user_ids)}


@app.get("/leads/template")
def lead_template(who: Caller = Depends(admin)) -> dict:
    """The lead sheet to fill in: its columns are the database's column names."""
    return {"filename": "leads_template.csv", "columns": CSV_COLUMNS, "csv": csv_template()}


@app.post("/leads/bulk-upload")
async def bulk_upload(file: UploadFile = File(...), who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Add leads from an uploaded CSV, then assign them (admin rules first, then performance matching).

    The upload is kept even if assignment fails.
    """
    leads, skipped = parse_lead_csv(await file.read(), settings.lead_upload_max_rows)
    db.add_all(leads)
    db.commit()
    result = {"status": "success", "leads_added": len(leads), "skipped": skipped}
    if leads:  # admin rules first, then performance matching; the upload stands if either fails
        try:
            report = await matching.run(db, dry_run=False, rules_plan=_rules_plan)
            result["auto_assigned"] = {**report["rules"], "assigned": report["rules"].get("assigned", 0) + report["assigned"],
                                       "by_rules": report["rules"].get("assigned", 0), "by_performance": report["assigned"]}
        except (HTTPException, matching.ResultsUnavailable) as exc:
            result["auto_assigned"] = {"assigned": 0, "error": getattr(exc, "detail", None) or str(exc)}
    return result


# ── Assignment rules ─────────────────────────────────────────────────────────
def rule_dict(rule: AssignmentRule) -> dict:
    """An assignment rule as a dict for JSON (also under the old field name 'categories')."""
    return {"id": rule.id, "name": rule.name, "position": rule.position, "active": bool(rule.active),
            "wealth_segments": json.loads(rule.wealth_segments or "[]"),
            "categories": json.loads(rule.wealth_segments or "[]"),  # old name
            "channel": rule.channel, "team_id": rule.team_id, "user_ids": json.loads(rule.user_ids or "[]"),
            "max_per_learner": rule.max_per_learner or 0}


def _ordered_rules(db: Session) -> List[AssignmentRule]:
    """Every assignment rule, in the order they are tried."""
    return db.query(AssignmentRule).order_by(AssignmentRule.position, AssignmentRule.id).all()


def _write_rule(rule: AssignmentRule, payload: RuleIn) -> None:
    """Copy a rule's fields from the request, checking the segments and who gets the leads."""
    segments = payload.categories if payload.categories is not None and not payload.wealth_segments else payload.wealth_segments
    bad = [c for c in segments if c not in WEALTH_SEGMENTS]
    if bad:
        raise HTTPException(status_code=400, detail=f"Unknown segment: {', '.join(bad)}")
    if not (payload.channel or payload.team_id or payload.user_ids):
        raise HTTPException(status_code=400, detail="Choose who gets the leads: a channel, a sales campaign or staff")
    rule.name, rule.active, rule.max_per_learner = payload.name.strip(), payload.active, payload.max_per_learner
    rule.wealth_segments = json.dumps(segments)
    # one audience per rule, as the assign drawer sends it
    rule.channel = payload.channel if payload.channel else None
    rule.team_id = payload.team_id if not payload.channel else None
    rule.user_ids = json.dumps(payload.user_ids if not (payload.channel or payload.team_id) else [])


async def apply_rules(db: Session, dry_run: bool) -> dict:
    """Hand every unassigned lead to a learner by the rules (see leads.plan_assignment)."""
    return (await _rules_plan(db, dry_run))[0]


async def _rules_plan(db: Session, dry_run: bool):
    """The rules' report and the ids of the leads they hand out (committed unless dry_run).
    With no active rule nothing is looked up."""
    if not db.query(AssignmentRule).filter(AssignmentRule.active.is_(True)).first():
        return {"assigned": 0, "unmatched": 0, "rules": [], "pool": 0, "dry_run": dry_run}, set()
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
    for (user_id,) in db.query(Lead.user_id).filter(Lead.user_id.isnot(None)).all():
        load[user_id] = load.get(user_id, 0) + 1
    pool = db.query(Lead).filter(Lead.user_id.is_(None)).order_by(Lead.id).all()
    plan, report = plan_assignment(pool, rules, learners, load)
    if not dry_run:
        for lead, user_id in plan:
            lead.user_id = user_id
            lead.assignment_reason = None
        db.commit()
    return {**report, "pool": len(pool), "dry_run": dry_run}, {lead.id for lead, _ in plan}


@app.get("/leads/rules")
def list_rules(who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """List the assignment rules and the wealth segments they can use (admins only)."""
    return {"rules": [rule_dict(r) for r in _ordered_rules(db)], "wealth_segments": WEALTH_SEGMENTS, "categories": WEALTH_SEGMENTS}


@app.post("/leads/rules")
def create_rule(payload: RuleIn, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Add an assignment rule at the end of the order (admins only)."""
    rule = AssignmentRule(position=(max((r.position for r in _ordered_rules(db)), default=-1) + 1))
    _write_rule(rule, payload)
    db.add(rule)
    db.commit()
    return rule_dict(rule)


@app.put("/leads/rules/{rule_id}")
def update_rule(rule_id: int, payload: RuleIn, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Change an assignment rule (admins only)."""
    rule = db.get(AssignmentRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    _write_rule(rule, payload)
    db.commit()
    return rule_dict(rule)


@app.delete("/leads/rules/{rule_id}")
def delete_rule(rule_id: int, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Delete an assignment rule (admins only)."""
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


# ── Performance-based lead assignment (performance.py, matching.py) ──────────
_tasks: set = set()


def trigger_matching(why: str) -> None:
    """Run the matching in the background: the caller (a graded test, a scored call) does not wait for it."""
    if not settings.auto_assign_on_results:
        return
    task = asyncio.get_running_loop().create_task(matching.run_quietly(store.session, _rules_plan, why))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


@app.get("/admin/leads/performance")
async def performance_preview(who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Every learner's profile, tier and the leads they would get now (nothing is assigned)."""
    try:
        return await matching.run(db, dry_run=True, rules_plan=_rules_plan)
    except matching.ResultsUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/admin/leads/performance/apply")
async def performance_apply(who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Assign leads by learner performance, after the admin rules (admins only)."""
    try:
        return await matching.run(db, dry_run=False, rules_plan=_rules_plan)
    except matching.ResultsUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/leads/my-profile")
async def my_profile(who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """The learner's skill profile, tier and what is holding back new leads."""
    try:
        mine = await matching.profiles(db, [who.id])
    except matching.ResultsUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    if not mine:
        raise HTTPException(status_code=404, detail="Only active sales learners have a lead profile")
    return {**mine[0].as_dict(), "open_leads": matching.open_load(db).get(who.id, 0)}


@app.post("/internal/leads/auto-assign", status_code=202)
async def auto_assign(reason: str = Body("results changed", embed=True)):
    """Called by assessment-engine and the monolith after a graded test or a scored Roleplay call."""
    trigger_matching(reason[:80])
    return {"queued": True}


@app.post("/guidance/invalidate")
def invalidate_guidance(payload: Invalidate, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Policies changed: cached guidance may recommend stale products, so regenerate on next view."""
    cleared = db.query(Lead).filter(Lead.ai_guidance.isnot(None)).update({Lead.ai_guidance: None}, synchronize_session=False)
    db.commit()
    policy_docs.forget_documents()  # a re-uploaded brochure must be re-read
    return {"ok": True, "cleared": cleared}


# ── The call ─────────────────────────────────────────────────────────────────
@app.get("/leads/{lead_id}/guidance")
async def guidance(lead_id: int, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """Pre-call guidance for a lead, generated once and then cached on the lead."""
    lead = _lead_for(db, lead_id, who)
    cached = guidance_from_cache(lead)
    if cached is None:
        cached = await sales_guidance(lead, await monolith.policy_titles())
        lead.ai_guidance = json.dumps(cached)
        db.commit()
    return {"lead": lead_dict(lead), "guidance": cached}


@app.post("/leads/{lead_id}/chat")
async def chat(lead_id: int, payload: ChatRequest, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """The simulated customer's reply to the learner's latest line, grounded in the policy brochure."""
    lead = _lead_for(db, lead_id, who)
    grounding = await policy_docs.grounding_for(db, lead)
    reply, source = await customer_reply(lead, [m.model_dump() for m in payload.message_history], grounding)
    return {"response": reply, "source": source}


@app.post("/leads/{lead_id}/evaluate")
async def evaluate(lead_id: int, payload: EvaluateRequest, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """Score a finished practice call and save it.

    The learner must have said enough words; learners are always scored as themselves.
    """
    user_id = (payload.user_id or who.id) if who.is_admin else who.id
    lead = _lead_for(db, lead_id, who)
    history = [m.model_dump() for m in payload.message_history]
    words = learner_word_count(history)  # checked before anything slow: the UI's minimum cannot be bypassed
    if words < settings.min_learner_words:
        raise HTTPException(status_code=400, detail=f"Say at least {settings.min_learner_words} words before ending the "
                                                    f"call (you said {words}).")
    data = await score_call(lead, history, await policy_docs.grounding_for(db, lead))
    emp, pers, pk = data["empathy_score"], data["persuasion_score"], data["product_knowledge_score"]
    overall = round((emp + pers + pk) / 3, 2)
    db.add(LeadCall(user_id=user_id, lead_id=lead_id, attempt_type="lead_roleplay", score_percent=overall,
                   product_knowledge_score=pk, empathy_score=emp, persuasion_score=pers, earned_marks=overall,
                   max_marks=100, answers_json=json.dumps(history), ai_feedback=json.dumps(data),
                   created_at=datetime.utcnow()))
    db.commit()
    await skills.refresh(settings.analytics_url, user_id, who)
    trigger_matching("a lead practice call")
    return {
        "scorecard": data["scorecard"],
        "score_percent": overall, "empathy": emp, "persuasion": pers, "product_knowledge": pk,
        "feedback": data["feedback"],
        "customer_verdict": data["customer_verdict"],
        "likelihood_percentage": data["likelihood_percentage"],
        "suggested_responses": data["suggested_responses"],
        "highlights": data["highlights"],
        "scored_by": data["scored_by"],
        "integrity_flag": data.get("integrity_flag"),
    }


# ── Roleplay-section scenarios (monolith → here, service token only; the gateway does not expose /internal) ──
@app.post("/internal/scenario/notes")
async def scenario_notes(payload: ScenarioCall, db: Session = Depends(get_db)):
    """What the scenario customer read in the brochure, and a claim to push back on, for their next line."""
    history = [m.model_dump() for m in payload.message_history]
    grounding = await policy_docs.grounding_for_scenario(db, payload.policy_id)
    return await brochure_notes(as_lead(payload.customer), history, grounding)


@app.post("/internal/scenario/score")
async def scenario_score(payload: ScenarioCall, db: Session = Depends(get_db)):
    """The grounded scorecard for a scenario call; 400 when the learner said too little to grade."""
    history = [m.model_dump() for m in payload.message_history]
    try:
        return await score_call(as_lead(payload.customer), history,
                                await policy_docs.grounding_for_scenario(db, payload.policy_id))
    except CallTooShort as short:
        raise HTTPException(status_code=400, detail=f"Say at least {settings.min_learner_words} words before ending "
                                                    f"the call (you said {short.words}).")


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
        query = query.filter(Lead.user_id == who.id)
    return [lead_aliases(row(l)) for l in query.order_by(Lead.id.desc()).limit(5000).all()]


@app.get("/export/attempt-rows")
def export_attempt_rows(who: Caller = Depends(caller), db: Session = Depends(get_db)) -> List[dict]:
    """Call attempts as full rows, newest first (merged into the bootstrap's 'attempts'). Learners: their own."""
    query = db.query(LeadCall)
    if not who.is_admin:
        query = query.filter(LeadCall.user_id == who.id)
    # listed with test attempts, so in their shape: the lead id goes out as assessment_id too
    return [{**row(a), "assessment_id": a.lead_id} for a in query.order_by(LeadCall.id.desc()).all()]


@app.get("/admin/leads/summary")
async def lead_summary(who: Caller = Depends(admin), db: Session = Depends(get_db)) -> List[dict]:
    """Every lead with its practice-quiz record (the bootstrap's 'lead_admin', moved from the monolith)."""
    names = {u["id"]: u["name"] for u in await monolith.auth().users()}
    by_lead: dict = {}
    for attempt in db.query(LeadCall).filter(LeadCall.attempt_type == "lead_practice").all():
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
        rows.append({**lead_aliases(row(lead)), "attempt_count": len(tries),
                     "top_scorer": names.get(top.user_id) if top else None,
                     "top_score": top.score_percent if top else None})
    return rows


@app.get("/export/attempts")
def export_attempts(user_id: Optional[int] = None, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """Practice-call scorecards for analytics-service. Learners get only their own."""
    if not who.is_admin:
        user_id = who.id
    query = db.query(LeadCall).filter(LeadCall.attempt_type == "lead_roleplay")
    if user_id is not None:
        query = query.filter(LeadCall.user_id == user_id)
    rows = []
    for att in query.order_by(LeadCall.id.desc()).all():
        try:
            feedback = json.loads(att.ai_feedback or "{}")
        except ValueError:
            feedback = {}
        feedback = feedback if isinstance(feedback, dict) else {}
        rows.append({"id": att.id, "user_id": att.user_id, "lead_id": att.lead_id, "score_percent": att.score_percent,
                     "product_knowledge_score": att.product_knowledge_score, "persuasion_score": att.persuasion_score,
                     "empathy_score": att.empathy_score, "customer_verdict": feedback.get("customer_verdict", "—"),
                     "feedback": feedback.get("feedback", ""), "integrity_flag": feedback.get("integrity_flag"),
                     "created_at": att.created_at.isoformat() + "Z" if att.created_at else None})
    return rows


@app.post("/tts")
async def tts(payload: TTSRequest, who: Caller = Depends(caller)):
    """Turn one customer line into speech and return its URL."""
    if len(payload.text) > settings.tts_max_chars:
        raise HTTPException(status_code=413, detail=f"Text too long for one spoken line (max {settings.tts_max_chars} characters)")
    return {"audio_url": await speak(payload.text, payload.voice, settings.tts_timeout)}
