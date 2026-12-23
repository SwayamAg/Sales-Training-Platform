"""assessment-engine verification suite.

Runs on a temporary copy of training.db, with the monolith in-process for the routes the
engine needs from it (users, teams, videos). Callers are identified the way the gateway
does it: X-User-ID / X-User-Role / X-User-Channel headers.

    python -m pytest microservices/assessment_engine/test_service.py
"""
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="assessment_engine_test_"))
shutil.copy(ROOT / "training.db", TMP / "training.db")
os.environ["TRAINING_DATABASE_URL"] = f"sqlite:///{(TMP / 'training.db').as_posix()}"
os.environ["TRAINING_GENERATED_DIR"] = str(TMP / "generated")
os.environ["TRAINING_UPLOAD_DIR"] = str(TMP / "uploads")
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.config import get_settings  # noqa: E402
from backend.main import app as monolith_app  # noqa: E402
from microservices.core_auth_service.main import app as auth_app  # noqa: E402
from microservices.core_auth_service.models import User  # noqa: E402
from microservices.assessment_engine import models, monolith  # noqa: E402
from microservices.assessment_engine.models import Assessment, Attempt, ProctorEvent  # noqa: E402
from microservices.common import skills  # noqa: E402
from microservices.assessment_engine.config import settings  # noqa: E402
from microservices.assessment_engine.grading import is_answer_wrong, score_answers, written_score  # noqa: E402
from microservices.assessment_engine.main import app  # noqa: E402
from microservices.testkit import SkillRefreshRecorder, ThreadedTransport, auth_db, engine_db, use_temp_databases  # noqa: E402

if TMP.as_posix() not in get_settings().database_url:
    pytest.skip("a backend module was already imported against the real database", allow_module_level=True)

Q_MCQ = {"qid": "x1", "type": "MCQ", "question_type": "MCQ", "prompt": "Grace period for monthly mode?",
         "options": ["15 days", "30 days"], "answer": "15 days", "marks": 1, "topic": "Grace Period", "policy_id": 6}
Q_SCN = {"qid": "x2", "type": "Scenario", "question_type": "Scenario", "prompt": "Explain the free-look period.",
         "rubric": ["30 days", "cancel", "refund"], "ideal_answer": "30 days to cancel for a refund", "marks": 2,
         "topic": "Free-look", "policy_id": 6}


@pytest.fixture(scope="module")
def ctx():
    """Start assessment-engine with core-auth and the monolith on temporary databases."""
    settings.llm_enabled = False
    use_temp_databases(TMP, TMP / "training.db")
    recorder = skills.transport = SkillRefreshRecorder()
    with TestClient(auth_app) as auth, TestClient(monolith_app) as mono, TestClient(app) as client:
        monolith.transport = ThreadedTransport(mono)
        monolith.auth_transport = ThreadedTransport(auth)
        db = auth_db()
        try:
            learner = db.query(User).filter(User.role == "sales", User.active == 1).first()
            other = db.query(User).filter(User.role == "sales", User.active == 1, User.id != learner.id,
                                          User.channel != learner.channel).first()
            other = other or User(id=999, channel="Agency")
            admin = db.query(User).filter(User.role == "admin", User.active == 1).first()
            as_ = lambda u, role: {"X-User-ID": str(u.id), "X-User-Role": role, "X-User-Channel": u.channel or "HSBC"}
            yield {"c": client, "mono": mono, "admin": as_(admin, "admin"), "learner": as_(learner, "sales"),
                   "other": as_(other, "sales"), "learner_id": learner.id, "admin_id": admin.id, "skills": recorder}
        finally:
            db.close()
    monolith.transport = monolith.auth_transport = skills.transport = None
    shutil.rmtree(TMP, ignore_errors=True)


def compose(ctx, **overrides):
    """Create a test as the admin and return it."""
    body = {"title": "Engine test", "qids": ["x1", "x2"], "questions": [Q_MCQ, Q_SCN],
            "assigned_users": [ctx["learner_id"]], "pass_percent": 50, **overrides}
    res = ctx["c"].post("/tests", headers=ctx["admin"], json=body)
    assert res.status_code == 200, res.text
    return res.json()


def attempts(user_id: int, assessment_id: int) -> list:
    """Return a learner's attempts at a test, read from the database."""
    db = engine_db()
    try:
        return db.query(Attempt).filter(Attempt.user_id == user_id, Attempt.assessment_id == assessment_id).all()
    finally:
        db.close()


def test_identity_is_required(ctx):
    """Requests need the caller's identity, and composing needs an admin."""
    c = ctx["c"]
    assert c.get("/health").status_code == 200
    assert c.post("/tests", json={}).status_code == 401
    assert c.post("/tests", headers=ctx["learner"], json={"title": "x", "qids": []}).status_code == 403


def test_compose_and_assign(ctx):
    """Tests are created with the right marks and policy, and can be assigned."""
    test = compose(ctx)
    assert test["channel"] == "Global" and json.loads(test["user_ids"]) == [ctx["learner_id"]]
    assert test["max_marks"] == 3 and test["policy_id"] == 6 and test["created_at"].endswith("Z")
    general_first = compose(ctx, questions=[dict(Q_MCQ, policy_id=None), Q_SCN])
    assert general_first["policy_id"] == 6, "a general question first must not hide the test's policy"
    bad = ctx["c"].post("/tests", headers=ctx["admin"], json={"title": "x", "qids": ["a", "b"], "questions": [Q_MCQ]})
    assert bad.status_code == 400
    by_channel = ctx["c"].put(f"/assessments/{test['id']}/assign", headers=ctx["admin"], json={"channel": "Canara"}).json()
    assert by_channel["channel"] == "Canara" and by_channel["user_ids"] is None
    nobody = ctx["c"].put(f"/assessments/{test['id']}/assign", headers=ctx["admin"], json={"user_ids": [987654]})
    assert nobody.status_code == 400  # resolved by the monolith: no such active learner


def test_learner_paper_has_no_answers_and_is_checked(ctx):
    """Learner papers have no answers, and only assigned learners get them."""
    c = ctx["c"]
    test = compose(ctx)
    paper = c.get(f"/assessments/{test['id']}/paper", headers=ctx["learner"]).json()
    assert paper["question_count"] == 2
    for q in paper["questions"]:
        assert not {"answer", "rubric", "ideal_answer", "correct_answer"} & set(q)
        assert q["prompt"] and q["question_type"]
    assert "answer" in c.get(f"/assessments/{test['id']}/paper", headers=ctx["admin"]).json()["questions"][0]
    assert c.get(f"/assessments/{test['id']}/paper", headers=ctx["other"]).status_code == 403  # not assigned

    c.put(f"/assessments/{test['id']}/window", headers=ctx["admin"], json={"is_locked": 1})
    assert c.get(f"/assessments/{test['id']}/paper", headers=ctx["learner"]).status_code == 403
    past = (datetime.utcnow() - timedelta(days=1)).isoformat() + "Z"
    c.put(f"/assessments/{test['id']}/window", headers=ctx["admin"], json={"is_locked": 0, "active_window_end": past})
    closed = c.get(f"/assessments/{test['id']}/paper", headers=ctx["learner"])
    assert closed.status_code == 403 and "closed" in closed.json()["detail"]


def test_submit_grades_binds_identity_and_trusts_server_records(ctx):
    """Submitting grades as the caller and uses the server's proctoring records."""
    c = ctx["c"]
    test = compose(ctx)
    c.get(f"/assessments/{test['id']}/paper", headers=ctx["learner"])
    c.post("/proctor/events", headers=ctx["learner"], json={"event_type": "tab_switch"})
    res = c.post("/attempts", headers=ctx["learner"], json={
        "user_id": ctx["admin_id"],  # spoof attempt: ignored for learners
        "assessment_id": test["id"], "answers": {"0": "15 days", "1": "You have 30 days to cancel and get a refund"},
        "proctor_warnings": 0, "duration_seconds": 99999})
    assert res.status_code == 200, res.text
    result = res.json()
    assert result["score_percent"] == 100.0 and result["status"] == "Pass" and result["wrong_questions"] == []
    assert result["ai_feedback"]["status"] == "Pass"  # LLM off: the plain summary, as before
    assert attempts(ctx["admin_id"], test["id"]) == []
    [attempt] = attempts(ctx["learner_id"], test["id"])
    assert attempt.proctor_warnings == 1, "the server saw a violation the browser did not report"
    assert attempt.duration_seconds < 600, "time is measured from when the paper was issued"

    wrong = c.post("/attempts", headers=ctx["learner"], json={"assessment_id": test["id"], "answers": {"0": "30 days"}}).json()
    assert wrong["status"] == "Fail" and [w["index"] for w in wrong["wrong_questions"]] == [0, 1]
    assert c.post("/attempts", headers=ctx["other"], json={"assessment_id": test["id"], "answers": {}}).status_code == 403
    admin_for_learner = c.post("/attempts", headers=ctx["admin"], json={
        "user_id": ctx["learner_id"], "assessment_id": test["id"], "answers": {"0": "15 days"}})
    assert admin_for_learner.status_code == 200 and len(attempts(ctx["learner_id"], test["id"])) == 3


def age_history(user_id: int) -> None:
    """Move this learner's earlier proctoring events a day back, so a test sees only its own."""
    db = engine_db()
    try:
        for event in db.query(ProctorEvent).filter(ProctorEvent.user_id == user_id):
            event.occurred_at -= timedelta(days=1)
        db.commit()
    finally:
        db.close()


def test_reopening_the_paper_does_not_reset_the_record(ctx):
    """BUG-29: the clock and the violation count used to restart at the latest paper issue."""
    c = ctx["c"]
    age_history(ctx["learner_id"])
    test = compose(ctx, title="Reopen check")
    c.get(f"/assessments/{test['id']}/paper", headers=ctx["learner"])
    c.post("/proctor/events", headers=ctx["learner"], json={"event_type": "tab_switch", "assessment_id": test["id"]})
    db = engine_db()
    try:  # the first issue was 20 minutes ago
        first = db.query(ProctorEvent).filter(ProctorEvent.user_id == ctx["learner_id"], ProctorEvent.assessment_id == test["id"],
                                              ProctorEvent.event_type.in_(["paper_issued", "tab_switch"])).all()
        for event in first:
            event.occurred_at -= timedelta(minutes=20)
        db.commit()
    finally:
        db.close()
    c.get(f"/assessments/{test['id']}/paper", headers=ctx["learner"])  # re-opened just before submitting
    c.post("/attempts", headers=ctx["learner"], json={"assessment_id": test["id"], "answers": {"0": "15 days"}})
    [attempt] = attempts(ctx["learner_id"], test["id"])
    assert attempt.duration_seconds >= 20 * 60 and attempt.proctor_warnings == 1

    # the next sitting starts fresh after a submission
    c.get(f"/assessments/{test['id']}/paper", headers=ctx["learner"])
    c.post("/attempts", headers=ctx["learner"], json={"assessment_id": test["id"], "answers": {"0": "15 days"}})
    latest = max(attempts(ctx["learner_id"], test["id"]), key=lambda a: a.id)
    assert latest.duration_seconds < 60 and latest.proctor_warnings == 0


def test_server_flags_overtime_and_answers_without_a_paper(ctx):
    """Late submissions and answers without an issued paper are flagged."""
    c = ctx["c"]
    age_history(ctx["learner_id"])
    test = compose(ctx, title="Overtime check", duration_minutes=1)
    c.get(f"/assessments/{test['id']}/paper", headers=ctx["learner"])
    db = engine_db()
    try:
        issued = db.query(ProctorEvent).filter(ProctorEvent.user_id == ctx["learner_id"], ProctorEvent.assessment_id == test["id"],
                                               ProctorEvent.event_type == "paper_issued").one()
        issued.occurred_at -= timedelta(seconds=60 + settings.overtime_grace_seconds + 30)
        db.commit()
    finally:
        db.close()
    c.post("/attempts", headers=ctx["learner"], json={"assessment_id": test["id"], "answers": {"0": "15 days"},
                                                      "proctor_warnings": 0})
    [late] = attempts(ctx["learner_id"], test["id"])
    assert late.proctor_warnings == 1  # the countdown is the browser's; the server still sees the overrun

    # answers for a paper that was never fetched in this sitting
    c.post("/attempts", headers=ctx["learner"], json={"assessment_id": test["id"], "answers": {"0": "15 days"}})
    blind = max(attempts(ctx["learner_id"], test["id"]), key=lambda a: a.id)
    assert blind.proctor_warnings == 1
    log = {e["event_type"] for e in c.get("/proctor/events", headers=ctx["admin"],
                                          params={"user_id": ctx["learner_id"], "assessment_id": test["id"]}).json()}
    assert {"overtime", "no_paper_issued"} <= log
    # an admin entering a result for a learner is not flagged
    c.post("/attempts", headers=ctx["admin"], json={"user_id": ctx["learner_id"], "assessment_id": test["id"], "answers": {}})
    assert max(attempts(ctx["learner_id"], test["id"]), key=lambda a: a.id).proctor_warnings == 0


def test_own_database_with_a_one_time_legacy_import(ctx):
    """Legacy tests are copied from training.db once, keeping their ids."""
    db = engine_db()
    try:
        legacy_ids = {a.id for a in db.query(Assessment).all()} & {3, 4, 5}
    finally:
        db.close()
    assert legacy_ids == {3, 4, 5}, "the legacy tests were copied from training.db with their ids"
    before = len(attempts(ctx["learner_id"], 3)) + _count(Assessment)
    models.init_db()  # a restart must not import twice
    assert len(attempts(ctx["learner_id"], 3)) + _count(Assessment) == before
    assert "assessment.db" in settings.database_url and TMP.as_posix() in settings.database_url


def _count(model) -> int:
    """Number of rows of a model in the engine's database."""
    db = engine_db()
    try:
        return db.query(model).count()
    finally:
        db.close()


def test_skill_averages_and_cheat_count_reach_core_auth(ctx):
    """Skill averages and cheat counts are sent to core-auth."""
    db = auth_db()
    try:
        before = db.get(User, ctx["learner_id"]).cheat_count or 0
    finally:
        db.close()
    res = ctx["c"].post("/proctor/events", headers=ctx["learner"], json={"event_type": "fullscreen_exit"}).json()
    assert res["cheat_count"] == before + 1
    # averages span tests and calls, so analytics-service computes them; the engine asks after each attempt
    assert ctx["learner_id"] in ctx["skills"].users


def test_graded_export_rebuilds_the_paper_the_learner_sat(ctx):
    """Reports grade from /export/attempts; for a dynamic test it must rebuild that learner's own subset."""
    pool = [dict(Q_MCQ, qid=f"m{i}", prompt=f"MCQ {i}") for i in range(6)] +            [dict(Q_SCN, qid=f"s{i}", prompt=f"Scenario {i}") for i in range(3)]
    test = compose(ctx, qids=[q["qid"] for q in pool], questions=pool, is_dynamic=True, mcq_count=3, scenario_count=1)
    paper = ctx["c"].get(f"/assessments/{test['id']}/paper", headers=ctx["learner"]).json()["questions"]
    ctx["c"].post("/attempts", headers=ctx["learner"], json={"assessment_id": test["id"], "answers": {"0": "15 days"}})
    exported = [a for a in ctx["c"].get("/export/attempts", headers=ctx["admin"], params={"user_id": ctx["learner_id"]}).json()
                if a["assessment_id"] == test["id"]][0]
    assert [q["prompt"] for q in exported["questions"]] == [q["prompt"] for q in paper] and len(paper) == 4
    assert exported["questions"][0]["answer_given"] == "15 days"


def test_admin_management_routes(ctx):
    """Approve, window, question review and delete work for admins."""
    c, h = ctx["c"], ctx["admin"]
    test = compose(ctx)
    assert c.post(f"/assessments/{test['id']}/approve", headers=h).json() == {"ok": True}
    assert c.post("/assessments/approve-bulk", headers=h, json={"ids": [test["id"]]}).json()["approved"] == 1
    window = c.put(f"/assessments/{test['id']}/window", headers=h, json={"title": "Renamed", "pass_percent": 150}).json()
    assert window["title"] == "Renamed" and window["pass_percent"] == 100.0
    questions = c.get("/questions", headers=h).json()["questions"]
    index = next(q["question_index"] for q in questions if q["assessment_id"] == test["id"])
    reviewed = c.post("/questions/review", headers=h, json={"items": [{"assessment_id": test["id"], "question_index": index,
                                                                         "review_status": "Rejected"}]})
    assert reviewed.json()["updated"] == 1
    log = c.get("/proctor/events", headers=h, params={"user_id": ctx["learner_id"]}).json()
    assert {"paper_issued", "submitted", "tab_switch"} <= {e["event_type"] for e in log}
    assert c.delete(f"/assessments/{test['id']}", headers=h).json() == {"ok": True}
    assert c.get(f"/assessments/{test['id']}/paper", headers=h).status_code == 404


# ── Written answers (§3.2: keyword stuffing) ─────────────────────────────────
LEGACY_SHORT = {"prompt": "Explain this brochure point to a customer in simple language: "
                          "A term plan offers life cover for a defined period.",
                "rubric": ["offers", "cover", "defined", "period", "customer", "need", "condition"]}


@pytest.mark.parametrize("question,answer,passes", [
    (Q_SCN, "You have 30 days to cancel and get a refund", True),
    (Q_SCN, "If you change your mind, you can cancel within 30 days and we refund the premium.", True),
    (LEGACY_SHORT, "Sir, this plan covers your family for a fixed number of years you choose. If something happens to you "
                   "in that period, they get the money, so it suits a customer whose need is protection, on the condition "
                   "that premiums are paid.", True),
    (Q_SCN, "30 days, cancel, refund", False),                      # a keyword list
    (Q_SCN, "30 days cancel refund free look", False),              # keywords without sentences
    (LEGACY_SHORT, "offers cover defined period customer need condition", False),
    (LEGACY_SHORT, "A term plan offers life cover for a defined period. customer need condition", False),  # the question pasted back
    (Q_SCN, "cancel", False),                                       # a fragment
    (Q_SCN, "The concealed thing", False),                          # "cancel" is not inside "concealed" any more
    (Q_SCN, "30 days", False),                                      # the figure alone: partly right (0.4)
    (Q_SCN, "You have 300 days to cancel and get a refund", False), # wrong figure, "30" is not inside "300"
])
def test_written_answers_need_an_explanation_not_keywords(question, answer, passes):
    """Written answers pass only with an explanation, not a list of keywords."""
    score, note = written_score(question, answer)
    assert (score >= 0.6) is passes, (score, note)
    assert is_answer_wrong(question, answer) is not passes
    percent, weak = score_answers([dict(question, topic="Free-look")], {"0": answer})
    assert (percent >= 60) is passes and ("Free-look" in weak) is not passes


def test_graded_export_explains_written_marks(ctx):
    """The attempt export explains how written answers were marked."""
    c = ctx["c"]
    test = compose(ctx, title="Stuffing check")
    c.get(f"/assessments/{test['id']}/paper", headers=ctx["learner"])
    res = c.post("/attempts", headers=ctx["learner"], json={"assessment_id": test["id"],
                                                            "answers": {"0": "15 days", "1": "30 days, cancel, refund"}})
    # by marks: MCQ right (1 of 1) + stuffed scenario (figure 0.4 + 0.6 x keyword list 0.3 = 0.58 of 2 marks), out of 3
    assert res.json()["score_percent"] == 72.0
    results = res.json()["question_results"]
    assert [q["earned_marks"] for q in results] == [1.0, 1.16] and results[1]["partly_correct"]
    exported = [a for a in c.get("/export/attempts", headers=ctx["admin"], params={"user_id": ctx["learner_id"]}).json()
                if a["assessment_id"] == test["id"]][0]
    written = next(q for q in exported["questions"] if q["type"] != "MCQ")
    assert written["correct"] is False and "keywords" in written["grading_note"]


def test_a_bare_figure_earns_part_of_the_marks():
    assert written_score(Q_SCN, "30 days")[0] == 0.4
    assert written_score(Q_SCN, "30 days")[1].startswith("figure correct")
    assert written_score(Q_SCN, "40 days")[0] == 0.0


def test_scores_are_weighted_by_marks():
    # MCQ (1 mark) wrong, scenario (2 marks) fully right: 2 of 3 marks, not 1 of 2 questions
    percent, _ = score_answers([Q_MCQ, Q_SCN], {"0": "30 days", "1": "You have 30 days to cancel and get a refund"})
    assert percent == 66.67


Q_BLANK = {"qid": "x3", "type": "FillBlank", "question_type": "FillBlank", "marks": 1, "topic": "Loyalty", "policy_id": 6,
           "prompt": 'Fill in the blank: "Guaranteed Loyalty Addition is _____ of the Guaranteed Sum Assured."', "answer": "25%"}


@pytest.mark.parametrize("given,right", [("25%", True), ("25 %", True), ("25 percent", True), ("250%", False),
                                         ("", False), ("50%", False)])
def test_fill_in_the_blank_is_marked_on_the_figure(given, right):
    assert is_answer_wrong(Q_BLANK, given) is not right
    assert score_answers([Q_BLANK], {"0": given})[0] == (100.0 if right else 0.0)


def test_fill_in_the_blank_is_objective_not_a_scenario():
    from microservices.assessment_engine.feedback import is_written
    from microservices.assessment_engine.grading import is_objective
    assert is_objective(Q_BLANK) and not is_written(Q_BLANK) and is_written(Q_SCN)


def test_model_rubrics_written_as_one_phrase_are_split():
    from microservices.assessment_engine.grading import rubric_parts
    rubric = ["80% of Total Premiums Paid, suicide within 12 months, surrender value"]
    assert rubric_parts(rubric) == (["80%", "12 months"], ["total premiums paid", "suicide within", "surrender value"])
    q = {"prompt": "A nominee asks what the family receives.", "rubric": rubric}
    right = ("For suicide within 12 months of the cover starting, the nominee gets the higher of 80% of total "
             "premiums paid or the surrender value on the date of death.")
    assert written_score(q, right)[0] == 1.0
    padded = {"prompt": "He asks how much he can borrow.", "rubric": ["80% of prevailing Surrender Value, loan facility, contingent need"]}
    assert written_score(padded, "You can borrow up to 80% of the prevailing surrender value as a loan.")[0] >= 0.8


def test_attempt_mistakes_feed_the_remedial_lesson(ctx):
    c = ctx["c"]
    test = compose(ctx, title="Remedial check")
    c.get(f"/assessments/{test['id']}/paper", headers=ctx["learner"])
    res = c.post("/attempts", headers=ctx["learner"], json={"assessment_id": test["id"], "answers": {"0": "30 days", "1": ""}}).json()
    mistakes = c.get(f"/attempts/{res['attempt_id']}/mistakes", headers=ctx["learner"]).json()
    assert [m["topic"] for m in mistakes["mistakes"]] == ["Grace Period", "Free-look"]
    assert mistakes["mistakes"][1]["figure"] == "30 days"
    assert c.get(f"/attempts/{res['attempt_id']}/mistakes", headers=ctx["admin"]).status_code == 200
