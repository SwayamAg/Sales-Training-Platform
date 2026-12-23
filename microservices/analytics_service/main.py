"""analytics-service: executive and learner reports, coaching, the learner's phases and progress,
and the leaderboard. Computes from the owners' exports on each request (data volumes are small);
materialised snapshots are the next step if that ever gets slow."""
import asyncio
import json
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException

from ..common.identity import Caller, admin, caller
from ..grounding import llm
from . import reports, sources
from .config import settings

app = FastAPI(title="Sales Training Platform - Analytics Service", version="1.0.0")


def _own(who: Caller, user_id: int) -> None:
    """Allow admins, or learners asking about themselves (403 otherwise)."""
    if not who.is_admin and who.id != user_id:
        raise HTTPException(status_code=403, detail="Learners can only see their own progress")


async def _ask(system: str, prompt: str):
    """Ask the AI model; return None when it is unavailable or answers with nothing."""
    try:
        return (await llm.complete(settings, system, prompt)).strip() or None
    except llm.LLMUnavailable:
        return None


@app.get("/health")
async def health():
    """Health check."""
    return {"service": settings.service_name, "status": "healthy"}


@app.get("/reports/executive")
async def executive(who: Caller = Depends(admin), user_ids: Optional[str] = None):
    """The executive report; user_ids (comma-separated) narrows it to those learners, e.g. the channels and
    sales campaigns picked on the admin dashboard. An empty list means no learners, not everyone."""
    users, tests, attempts, calls = await asyncio.gather(
        sources.users(), sources.tests(who), sources.test_attempts(who), sources.calls(who))
    if user_ids is not None:
        wanted = {int(x) for x in user_ids.split(",") if x.strip().isdigit()}
        users = [u for u in users if u["id"] in wanted]
    return reports.executive(users, tests, attempts, calls)


@app.get("/reports/team-skills")
async def team_skills(channel: Optional[str] = None, team_id: Optional[int] = None, who: Caller = Depends(admin)):
    """Team skill averages for one channel and/or one sales campaign (team)."""
    members = set(await sources._auth().resolve_learners(team_id=team_id)) if team_id else None
    return {**reports.team_skills(await sources.users(), channel or None, members), "team_id": team_id}


@app.post("/reports/executive/ai-summary")
async def executive_summary(who: Caller = Depends(admin)):
    # FUTURE: the LLM writes a new summary on every request (slow on local models). Cache it for a few
    # hours, or build it nightly, keyed by the data it was written from.
    """An AI-written summary of the executive report for senior management (admins only).

    Falls back to a summary built from the numbers when the model is unavailable.
    """
    report = await executive(who, None)
    summary = await _ask(
        "You are the head of sales training at an Indian life insurer, writing for senior management. Be concise and specific.",
        "Write a short executive summary (5-7 markdown bullet points) of this training data: overall readiness, "
        "channel comparison, the biggest knowledge gaps, and 2 concrete actions for the training team. "
        "Only use the numbers given.\n\n" + json.dumps(report, default=str)[:12000])
    if summary:
        return {"summary": summary, "source": "ai"}
    return {"summary": reports.executive_fallback(report), "source": "offline"}


@app.get("/reports/learner/{user_id}")
async def learner(user_id: int, who: Caller = Depends(admin)):
    """Detailed report on one learner: tests, topics, calls and videos (admins only)."""
    users, tests, attempts, calls, learning = await asyncio.gather(
        sources.users(), sources.tests(who), sources.test_attempts(who, user_id), sources.calls(who, user_id),
        sources.learning(user_id))
    user = reports.find_user(users, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return reports.learner(user, tests, attempts, calls, learning)


@app.post("/reports/learner/{user_id}/coaching")
async def coaching(user_id: int, who: Caller = Depends(caller)):
    """Coaching for one learner. A trainer gets it about the learner (third person, by name); the learner
    asking for their own gets it addressed to them ("you")."""
    _own(who, user_id)
    report = await learner(user_id, Caller(id=0, role="admin", channel="") if not who.is_admin else who)
    name = report["user"]["name"]
    first = name.split()[0]
    for_trainer = who.is_admin
    compact = {k: report[k] for k in ("metrics", "summary", "integrity", "topics")}
    compact["recent_tests"] = [{k: t[k] for k in ("title", "score_percent", "status")} for t in report["tests"][:5]]
    compact["recent_calls"] = [{k: c[k] for k in ("score_percent", "verdict", "feedback")} for c in report["calls"][:3]]
    voice = (f"The reader is {first}'s trainer, not {first}. Write about {first} in the third person, using their name "
             f"and they/them pronouns (e.g. \"{first} explains term cover well\"). Never address the reader as \"you\"."
             if for_trainer else
             f"The reader is {first}, the learner. Speak to them directly as \"you\" (e.g. \"You explain term cover well\").")
    advice = await _ask(
        "You are a supportive but direct sales coach at an Indian life insurer.",
        f"Write personalised coaching for {name} as 4-6 markdown bullet points: what they do well, "
        "the specific gaps (cite topics and scores), and concrete practice steps for the next two weeks. "
        f"{voice} Use only the data given.\n\n" + json.dumps(compact, default=str)[:10000])
    if advice:
        return {"advice": advice, "source": "ai", "audience": "trainer" if for_trainer else "learner"}
    return {"advice": reports.coaching_fallback(report, for_trainer), "source": "offline",
            "audience": "trainer" if for_trainer else "learner"}


@app.get("/reports/leaderboard")
async def leaderboard(who: Caller = Depends(caller)):
    """The learner leaderboard, using each test's own pass mark."""
    users, tests, scores = await asyncio.gather(sources.users(), sources.tests(who), sources.scores(who))
    return reports.leaderboard(users, tests, scores)


@app.get("/users/{user_id}/phases")
async def phases(user_id: int, who: Caller = Depends(caller)):
    """A learner's progress through the three training phases (videos, tests, calls)."""
    _own(who, user_id)
    learning, tests, attempts = await asyncio.gather(
        sources.learning(user_id), sources.tests(who), sources.test_attempts(who, user_id))
    return reports.phases(learning, tests, attempts)


@app.get("/users/{user_id}/progress")
async def progress(user_id: int, who: Caller = Depends(caller)):
    """A learner's watched videos and attempts, without answer keys."""
    _own(who, user_id)
    learning, attempts, calls = await asyncio.gather(
        sources.learning(user_id), sources.test_attempts(who, user_id), sources.calls(who, user_id))
    for a in attempts:
        a.pop("questions", None)
    return {"watched_asset_ids": learning["watched_asset_ids"],
            "attempts": [{**a, "attempt_type": "assessment"} for a in attempts] +
                        [{**c, "attempt_type": "lead_roleplay"} for c in calls]}


@app.post("/users/{user_id}/skills/refresh")
async def refresh_skills(user_id: int, who: Caller = Depends(caller)):
    """Average skill scores over all of a learner's tests and calls, stored on their user record
    (called by assessment-engine and roleplay-service after each attempt)."""
    _own(who, user_id)
    tests, calls = await asyncio.gather(sources.test_attempts(who, user_id), sources.call_rows(who))
    rows = [a for a in tests + calls if a["user_id"] == user_id]
    averages = {}
    for field in ("product_knowledge_score", "empathy_score", "persuasion_score"):
        values = [r[field] for r in rows if r.get(field) is not None]
        if values:
            averages[field] = sum(values) / len(values)
    if averages:
        await sources.store_skills(user_id, averages)
    return {"ok": True, "user_id": user_id, **averages}
