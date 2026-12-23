"""Performance-based lead assignment: fetch each learner's results from their owners, build profiles
(performance.py) and hand pool leads to learners.

Results come from their owners' APIs: assessment attempts with per-question marks from assessment-engine,
scored Roleplay-section calls from the monolith, lead practice calls from this service's own lead_calls.
Runs after every graded assessment, every scored call and every lead upload; one run at a time."""
import asyncio
import json
import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from . import monolith
from .config import settings
from .models import Lead, LeadCall
from .performance import Profile, build_profile, plan

log = logging.getLogger(__name__)
_lock = asyncio.Lock()
# Tests point this at assessment-engine in-process
assessment_transport: Optional[httpx.AsyncBaseTransport] = None
ADMIN = {"X-User-ID": "0", "X-User-Role": "admin", "X-User-Channel": ""}


class ResultsUnavailable(Exception):
    """A results owner could not be reached: no learner is judged on partial data."""


async def assessment_attempts() -> List[dict]:
    """Every test attempt, from assessment-engine (raises ResultsUnavailable if it fails)."""
    try:
        async with httpx.AsyncClient(base_url=settings.assessment_service_url, timeout=settings.monolith_timeout * 3,
                                     transport=assessment_transport) as client:
            res = await client.get("/export/attempts", headers=ADMIN)
    except httpx.HTTPError as exc:
        raise ResultsUnavailable(f"assessment-engine unreachable: {exc}")
    if res.status_code >= 400:
        raise ResultsUnavailable(f"assessment-engine answered {res.status_code}")
    return res.json()


async def scenario_calls() -> List[dict]:
    """Scored scenario roleplay calls, from the monolith (raises ResultsUnavailable if it fails)."""
    try:
        return (await monolith.client().call("GET", "/api/internal/roleplay/calls")).json()
    except Exception as exc:
        raise ResultsUnavailable(f"Roleplay calls unavailable: {getattr(exc, 'detail', exc)}")


def lead_calls(db: Session) -> List[dict]:
    """This service's scored lead practice calls, in the shape of the monolith's scenario calls."""
    calls = []
    for att in db.query(LeadCall).filter(LeadCall.attempt_type == "lead_roleplay").all():
        try:
            data = json.loads(att.ai_feedback or "{}")
        except ValueError:
            data = {}
        card = data.get("scorecard") if isinstance(data, dict) else None
        if isinstance(card, dict):
            scores = {k: card[k]["score"] for k in ("persuasion", "empathy", "domain_knowledge")}
            flags = [f.get("severity", "") for f in card.get("compliance_flags") or []]
        else:  # calls scored before the grounded scorecard: 0-100 skill scores, no flags recorded
            scores = {"persuasion": (att.persuasion_score or 0) / 10, "empathy": (att.empathy_score or 0) / 10,
                      "domain_knowledge": (att.product_knowledge_score or 0) / 10}
            flags = []
        calls.append({"user_id": att.user_id, "source": "lead", "lead_id": att.lead_id,
                      "at": att.created_at.isoformat() if att.created_at else "", **scores, "flags": flags})
    return calls


async def learners() -> List[dict]:
    """Every active learner, from core-auth-service (raises ResultsUnavailable if it fails)."""
    try:
        users = await monolith.auth().users()
    except Exception as exc:
        raise ResultsUnavailable(f"core-auth-service unavailable: {getattr(exc, 'detail', exc)}")
    return [u for u in users if u.get("role") == "sales" and u.get("active") == 1]


async def profiles(db: Session, user_ids: Optional[List[int]] = None) -> List[Profile]:
    """Build a performance profile for each learner (or the given ones) from their tests and calls."""
    people, attempts, calls = await asyncio.gather(learners(), assessment_attempts(), scenario_calls())
    calls = calls + lead_calls(db)
    out = []
    for user in people:
        if user_ids is not None and user["id"] not in user_ids:
            continue
        out.append(build_profile(user["id"], [a for a in attempts if a.get("user_id") == user["id"]],
                                 [c for c in calls if c.get("user_id") == user["id"]], name=user.get("name") or ""))
    return out


def open_load(db: Session) -> Dict[int, int]:
    """Leads each learner holds and has not yet completed a scored practice call on."""
    practised = {(a.user_id, a.lead_id) for a in db.query(LeadCall.user_id, LeadCall.lead_id)
                 .filter(LeadCall.attempt_type == "lead_roleplay").all()}
    load: Dict[int, int] = {}
    for lead_id, user_id in db.query(Lead.id, Lead.user_id).filter(Lead.user_id.isnot(None)).all():
        if (user_id, lead_id) not in practised:
            load[user_id] = load.get(user_id, 0) + 1
    return load


async def run(db: Session, dry_run: bool, rules_plan: Callable[[Session, bool], Any]) -> Dict[str, Any]:
    """Admin rules first (overrides), then performance matching for every lead they leave in the pool."""
    async with _lock:
        rules_report, ruled = await rules_plan(db, dry_run)
        everyone = await profiles(db)
        pool = [lead for lead in db.query(Lead).filter(Lead.user_id.is_(None)).order_by(Lead.id).all()
                if lead.id not in ruled]
        load = open_load(db)
        before = dict(load)
        matched, report = plan(pool, everyone, load)
        if not dry_run:
            for lead, user_id, why in matched:
                lead.user_id = user_id
                lead.assignment_reason = why
            db.commit()
        by_user = {}
        for lead, user_id, why in matched:
            by_user.setdefault(user_id, []).append({"lead_id": lead.id, "name": lead.name, "wealth_segment": lead.wealth_segment, "category": lead.wealth_segment,
                                                     "reason": why})
        return {
            "dry_run": dry_run, "rules": rules_report, **report,
            "learners": [{**p.as_dict(), "open_leads": before.get(p.user_id, 0),
                          "new_leads": by_user.get(p.user_id, [])} for p in everyone],
        }


async def run_quietly(session_factory: Callable[[], Session], rules_plan, why: str) -> None:
    """Best effort, for triggers (a graded test, a scored call): a failure leaves the leads in the pool."""
    db = session_factory()
    try:
        report = await run(db, dry_run=False, rules_plan=rules_plan)
        log.info("Performance lead assignment after %s: %s lead(s) assigned", why, report["assigned"])
    except ResultsUnavailable as exc:
        log.warning("Performance lead assignment after %s skipped: %s", why, exc)
    except Exception:
        log.exception("Performance lead assignment after %s failed", why)
    finally:
        db.close()
