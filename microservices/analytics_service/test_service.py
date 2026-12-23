"""analytics-service verification suite.

Everything runs in-process on a temporary copy of training.db: core-auth-service (users), the
monolith (video progress), assessment-engine and roleplay-service (the data owners), and analytics on top.
Activity is created through the owners' APIs, then the reports are checked.

    python -m pytest microservices/analytics_service/test_service.py
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="analytics_test_"))
shutil.copy(ROOT / "training.db", TMP / "training.db")
(TMP / "generated").mkdir()
os.environ["TRAINING_DATABASE_URL"] = f"sqlite:///{(TMP / 'training.db').as_posix()}"
os.environ["TRAINING_GENERATED_DIR"] = str(TMP / "generated")
os.environ["TRAINING_UPLOAD_DIR"] = str(TMP / "uploads")
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.config import get_settings  # noqa: E402
from backend.auth import INTERNAL_TOKEN  # noqa: E402
from backend.main import app as monolith_app  # noqa: E402
from microservices.core_auth_service.main import app as auth_app  # noqa: E402
from microservices.core_auth_service.models import User  # noqa: E402
from microservices.analytics_service import sources  # noqa: E402
from microservices.analytics_service.config import settings  # noqa: E402
from microservices.analytics_service.main import app  # noqa: E402
from microservices.assessment_engine import monolith as engine_mono  # noqa: E402
from microservices.assessment_engine.config import settings as engine_settings  # noqa: E402
from microservices.assessment_engine.main import app as engine_app  # noqa: E402
from microservices.roleplay_service import monolith as roleplay_mono  # noqa: E402
from microservices.roleplay_service.config import settings as roleplay_settings  # noqa: E402
from microservices.roleplay_service.main import app as roleplay_app  # noqa: E402
from microservices.common import skills  # noqa: E402
from microservices.testkit import (ThreadedTransport, auth_db, lead_results, people as find_people,  # noqa: E402
                                   use_temp_databases)
import httpx  # noqa: E402

if TMP.as_posix() not in get_settings().database_url:
    pytest.skip("backend was already imported against the real database", allow_module_level=True)

MCQ = [{"qid": f"q{i}", "type": "MCQ", "question_type": "MCQ", "prompt": f"Question {i}?", "options": ["A", "B"],
        "answer": "A", "marks": 1, "topic": "Grace Period" if i < 2 else "Free-look", "policy_id": 6} for i in range(4)]


@pytest.fixture(scope="module")
def ctx():
    """Start analytics with every service it reads from, on temporary databases, with two learners' results."""
    settings.llm_enabled = engine_settings.llm_enabled = roleplay_settings.llm_enabled = False
    (TMP / "generated" / "asset-40-preview.mp4").write_bytes(b"x")  # one playable video
    use_temp_databases(TMP, TMP / "training.db")
    skills.transport = httpx.ASGITransport(app=app)  # owners ask the real analytics app to refresh averages
    with TestClient(auth_app) as auth, TestClient(monolith_app) as mono, TestClient(engine_app) as engine, \
            TestClient(roleplay_app) as roleplay:
        engine_mono.transport = roleplay_mono.transport = ThreadedTransport(mono)
        engine_mono.auth_transport = roleplay_mono.auth_transport = ThreadedTransport(auth)
        sources.TRANSPORTS.update({"auth": ThreadedTransport(auth), "monolith": ThreadedTransport(mono),
                                   "assessment": ThreadedTransport(engine),
                                   "roleplay": ThreadedTransport(roleplay)})
        admin, learners = find_people(2)
        people = {"admin": admin, "a": learners[0], "b": learners[1]}
        h = {k: {"X-User-ID": str(v[0]), "X-User-Role": "admin" if k == "admin" else "sales", "X-User-Channel": v[1] or "HSBC"}
             for k, v in people.items()}

        # activity, created through the owners' APIs
        test = engine.post("/tests", headers=h["admin"], json={
            "title": "Analytics test", "qids": [q["qid"] for q in MCQ], "questions": MCQ, "pass_percent": 50,
            "assigned_users": [people["a"][0], people["b"][0]]}).json()
        for who, answers in (("a", {"0": "A", "1": "B", "2": "A", "3": "B"}), ("b", {"0": "B", "1": "B", "2": "B", "3": "A"})):
            engine.get(f"/assessments/{test['id']}/paper", headers=h[who])
            assert engine.post("/attempts", headers=h[who], json={"assessment_id": test["id"], "answers": answers}).status_code == 200
        lead_results(people["a"][0])  # performance matching: "a" counts as passed with a scored call
        lead = roleplay.get("/leads/practice", headers=h["a"]).json()[0]
        roleplay.post(f"/leads/{lead['id']}/evaluate", headers=h["a"], json={"message_history": [
            # over the 100 learner words a call needs before it is scored
            {"role": "agent", "content": "I understand. Who depends on your income? A term plan protects your family. " * 8}]})
        mono.post("/api/progress", headers={"X-Internal-Token": INTERNAL_TOKEN, **h["a"]}, json={"user_id": 0, "asset_id": 40})

        yield {"c": TestClient(app), "h": h, "people": people, "test": test}
    sources.TRANSPORTS.clear()
    engine_mono.transport = roleplay_mono.transport = skills.transport = None
    engine_mono.auth_transport = roleplay_mono.auth_transport = None
    shutil.rmtree(TMP, ignore_errors=True)


def test_access_rules(ctx):
    """Reports need an admin; learners can only see their own phases."""
    c, h, p = ctx["c"], ctx["h"], ctx["people"]
    assert c.get("/reports/executive").status_code == 401
    assert c.get("/reports/executive", headers=h["a"]).status_code == 403
    assert c.get(f"/reports/learner/{p['a'][0]}", headers=h["a"]).status_code == 403
    assert c.get(f"/users/{p['b'][0]}/phases", headers=h["a"]).status_code == 403
    assert c.get(f"/users/{p['a'][0]}/phases", headers=h["a"]).status_code == 200
    assert c.get("/reports/leaderboard", headers=h["a"]).status_code == 200


def test_executive_report(ctx):
    """The executive report counts attempts, passes and the hardest questions."""
    report = ctx["c"].get("/reports/executive", headers=ctx["h"]["admin"]).json()
    assert report["totals"]["attempts"] == 2 and report["totals"]["roleplay_calls"] == 1
    assert report["totals"]["passed"] == 1  # a scored 50% on a 50% test; b scored 25%
    [row] = [t for t in report["tests"] if t["id"] == ctx["test"]["id"]]
    assert row["pass_rate"] == 50.0
    hardest = report["top_failed_questions"][0]
    assert hardest["prompt"] == "Question 1?" and hardest["fail_rate"] == 100.0  # both learners missed it
    summary = ctx["c"].post("/reports/executive/ai-summary", headers=ctx["h"]["admin"]).json()
    assert summary["source"] == "offline" and "active learners" in summary["summary"]


def test_learner_report_uses_the_engines_grading(ctx):
    """The learner report uses assessment-engine's grading per question."""
    a = ctx["people"]["a"][0]
    report = ctx["c"].get(f"/reports/learner/{a}", headers=ctx["h"]["admin"]).json()
    [test] = report["tests"]
    assert test["status"] == "Pass" and [q["correct"] for q in test["questions"]] == [True, False, True, False]
    assert {t["topic"]: t["accuracy"] for t in report["topics"]} == {"Grace Period": 50.0, "Free-look": 50.0}
    assert report["summary"]["roleplay_calls"] == 1 and report["calls"][0]["verdict"]
    assert report["summary"]["videos_total"] >= 1 and report["summary"]["videos_watched"] == 1
    coaching = ctx["c"].post(f"/reports/learner/{a}/coaching", headers=ctx["h"]["admin"]).json()
    assert coaching["source"] == "offline" and coaching["advice"]


def test_phases_and_progress(ctx):
    """Phases and progress reflect the learner's videos, tests and calls, without answer keys."""
    a = ctx["people"]["a"][0]
    phases = ctx["c"].get(f"/users/{a}/phases", headers=ctx["h"]["a"]).json()
    assert phases["phase2"]["complete"] and phases["phase3"]["unlocked"] and phases["phase1"]["watched"] == 1
    progress = ctx["c"].get(f"/users/{a}/progress", headers=ctx["h"]["a"]).json()
    assert 40 in progress["watched_asset_ids"]
    assert {x["attempt_type"] for x in progress["attempts"]} == {"assessment", "lead_roleplay"}
    assert not any("questions" in x for x in progress["attempts"]), "no answer keys for learners"


def test_leaderboard_uses_each_tests_pass_mark(ctx):
    """The leaderboard uses each test's own pass mark, not a fixed 70%."""
    rows = {r["user_id"]: r for r in ctx["c"].get("/reports/leaderboard", headers=ctx["h"]["b"]).json()["leaderboard"]}
    a, b = ctx["people"]["a"][0], ctx["people"]["b"][0]
    assert rows[a]["best_score"] == 50.0 and rows[a]["passed"], "50% on a 50% test is a pass (the monolith assumed 70%)"
    assert not rows[b]["passed"]


def test_learners_never_receive_answer_keys_from_the_engine(ctx):
    """Analytics passes the caller's identity on; the engine's exports enforce it."""
    with TestClient(engine_app) as engine:
        own = engine.get("/export/attempts", headers=ctx["h"]["a"], params={"user_id": ctx["people"]["b"][0]}).json()
        assert own and all(r["user_id"] == ctx["people"]["a"][0] and "questions" not in r for r in own)
        assert set(engine.get("/export/scores", headers=ctx["h"]["a"]).json()[0]) == {"user_id", "assessment_id", "score_percent"}


def test_skill_averages_span_tests_and_calls(ctx):
    """After each attempt the owner asks analytics to refresh; the averages land on the user record."""
    a = ctx["people"]["a"][0]
    c, h = ctx["c"], ctx["h"]
    tests = c.get(f"/users/{a}/progress", headers=h["admin"]).json()["attempts"]
    expected = [r["product_knowledge_score"] for r in tests if r.get("product_knowledge_score") is not None]
    db = auth_db()
    try:
        stored = db.get(User, a).product_knowledge_score
    finally:
        db.close()
    assert expected and abs(stored - sum(expected) / len(expected)) < 0.01
    assert c.post(f"/users/{ctx['people']['b'][0]}/skills/refresh", headers=h["a"]).status_code == 403


def test_no_released_videos_is_not_counted_as_watched():
    """With no videos released, phase 1 is not complete but tests are still open."""
    from microservices.analytics_service import reports
    none = reports.phases({"playable_video_ids": [], "watched_asset_ids": [], "channel": "HSBC"}, [], [])
    assert none["phase1"]["no_videos"] and not none["phase1"]["complete"] and none["phase1"]["watched"] == 0
    assert none["phase2"]["unlocked"]  # tests are not held back when there is nothing to watch
    some = reports.phases({"playable_video_ids": [1, 2], "watched_asset_ids": [1], "channel": "HSBC"}, [], [])
    assert not some["phase1"]["complete"] and not some["phase2"]["unlocked"]
    done = reports.phases({"playable_video_ids": [1, 2], "watched_asset_ids": [1, 2], "channel": "HSBC"}, [], [])
    assert done["phase1"]["complete"] and done["phase2"]["unlocked"]


def test_team_skill_averages_filter_by_channel_and_sales_campaign():
    """Team skill averages count only active learners in the chosen channel."""
    from microservices.analytics_service.reports import team_skills

    def user(i, channel, pk, role="sales", active=1):
        """A user row for the test."""
        return {"id": i, "role": role, "active": active, "channel": channel,
                "product_knowledge_score": pk, "persuasion_score": 0, "empathy_score": 0}
    users = [user(1, "HSBC", 80), user(2, "HSBC", 60), user(3, "Agency", 40), user(4, "Agency", 0),
             user(5, "HSBC", 99, role="admin"), user(6, "HSBC", 10, active=0)]
    every = team_skills(users)
    assert (every["learners"], every["scored"], every["skills"]["product_knowledge"]) == (4, 3, 60)
    hsbc = team_skills(users, "HSBC")
    assert (hsbc["learners"], hsbc["skills"]["product_knowledge"]) == (2, 70)
    campaign = team_skills(users, None, {2, 3})
    assert (campaign["learners"], campaign["skills"]["product_knowledge"]) == (2, 50)
    both = team_skills(users, "Agency", {2, 3, 4})
    assert (both["learners"], both["scored"], both["skills"]["product_knowledge"]) == (2, 1, 40)
