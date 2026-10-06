"""Regression suite for the monolith's existing API, admin and learner journeys.

Runs against a temporary copy of training.db (plus temporary upload / generated
folders), so the real data is never modified. Needs no LLM: the AI-backed routes
are checked for their documented offline behaviour.

    python -m pytest backend/tests/test_api_regression.py
"""
import io
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="training_regression_"))
shutil.copy(ROOT / "training.db", TMP / "training.db")
(TMP / "uploads").mkdir()
(TMP / "generated").mkdir()
os.environ["TRAINING_DATABASE_URL"] = f"sqlite:///{(TMP / 'training.db').as_posix()}"
os.environ["TRAINING_UPLOAD_DIR"] = str(TMP / "uploads")
os.environ["TRAINING_GENERATED_DIR"] = str(TMP / "generated")
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.auth import create_token  # noqa: E402
from backend.config import get_settings  # noqa: E402
from backend.database import SessionLocal  # noqa: E402
from backend.main import app  # noqa: E402
from backend.models import Attempt, Lead, Policy, User  # noqa: E402

# Settings are cached on first import; if another test module imported the backend
# first, we would be pointed at the real database. Refuse rather than modify it.
if str(TMP.as_posix()) not in get_settings().database_url:
    pytest.skip("backend was already imported against the real database", allow_module_level=True)


@pytest.fixture(scope="module")
def ctx():
    with TestClient(app) as client:  # runs startup (migrations, seeding, qid backfill)
        db = SessionLocal()
        try:
            admin = db.query(User).filter(User.role == "admin", User.active == 1).first()
            learner = db.query(User).filter(User.role == "sales", User.active == 1).first()
            assert admin and learner, "the database copy needs an active admin and learner"
            yield {
                "client": client,
                "admin": {"Authorization": f"Bearer {create_token(admin)}"},
                "learner": {"Authorization": f"Bearer {create_token(learner)}"},
                "admin_id": admin.id,
                "learner_id": learner.id,
                "learner_channel": learner.channel,
            }
        finally:
            db.close()
    shutil.rmtree(TMP, ignore_errors=True)


def _count_attempts(user_id: int, attempt_type: str) -> int:
    db = SessionLocal()
    try:
        return db.query(Attempt).filter(Attempt.user_id == user_id, Attempt.attempt_type == attempt_type).count()
    finally:
        db.close()


# ── Auth & access control ────────────────────────────────────────────────────
def test_health_is_public(ctx):
    assert ctx["client"].get("/api/health").status_code == 200


def test_routes_need_a_token(ctx):
    assert ctx["client"].get("/api/bootstrap").status_code == 401
    assert ctx["client"].get("/api/bootstrap", headers={"Authorization": "Bearer forged"}).status_code == 401


def test_learner_cannot_call_admin_routes(ctx):
    c, h = ctx["client"], ctx["learner"]
    assert c.get("/api/users", headers=h).status_code == 403
    assert c.post("/api/admin/teams", json={"name": "x"}, headers=h).status_code == 403
    assert c.get("/api/question-bank", headers=h).status_code == 403
    assert c.get("/api/reports/executive", headers=h).status_code == 403


def test_create_user_then_login(ctx):
    c, h = ctx["client"], ctx["admin"]
    res = c.post("/api/users", json={"name": "Regression Rep", "email": "regression.rep@example.com",
                                     "password": "Secret-123", "channel": "HSBC"}, headers=h)
    assert res.status_code == 200, res.text
    user_id = res.json()["id"]
    assert c.post("/api/auth/login", json={"email": "regression.rep@example.com", "password": "wrong"}).status_code == 401
    login = c.post("/api/auth/login", json={"email": "regression.rep@example.com", "password": "Secret-123"})
    assert login.status_code == 200, login.text
    token = login.json()["token"]
    assert c.get("/api/bootstrap", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    assert c.put(f"/api/users/{user_id}", json={"branch": "Pune"}, headers=h).status_code == 200
    assert c.delete(f"/api/users/{user_id}", headers=h).status_code == 200
    assert c.get("/api/bootstrap", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_bootstrap_for_both_roles(ctx):
    for role in ("admin", "learner"):
        res = ctx["client"].get("/api/bootstrap", headers=ctx[role])
        assert res.status_code == 200, res.text
        assert isinstance(res.json(), dict) and res.json()


# ── Policies & documents ─────────────────────────────────────────────────────
def test_policy_pdfs_resolve(ctx):
    """BUG-01 regression: stored paths from other machines must still resolve."""
    db = SessionLocal()
    try:
        policy_ids = [p.id for p in db.query(Policy).filter(Policy.source_document_id.isnot(None)).all()]
    finally:
        db.close()
    assert policy_ids
    for pid in policy_ids:
        res = ctx["client"].get(f"/api/policies/{pid}/pdf", headers=ctx["learner"])
        assert res.status_code == 200, f"policy {pid}: {res.text}"
        assert res.content[:4] == b"%PDF"


def test_policy_channels_and_update(ctx):
    c = ctx["client"]
    assert c.get("/api/policies/channels", headers=ctx["learner"]).status_code == 200
    db = SessionLocal()
    try:
        policy = db.query(Policy).first()
        pid, summary = policy.id, policy.summary
    finally:
        db.close()
    res = c.put(f"/api/policies/{pid}", json={"summary": summary or "Summary"}, headers=ctx["admin"])
    assert res.status_code == 200, res.text


def test_upload_txt_document_without_autogeneration(ctx):
    text = ("Regression Plan brochure. The grace period is 30 days for annual mode. "
            "Minimum entry age is 18 years and maximum entry age is 60 years. ") * 10
    res = ctx["client"].post(
        "/api/documents/upload", headers=ctx["admin"],
        files={"file": ("regression-plan.txt", text.encode(), "text/plain")},
        data={"content_name": "Regression Plan", "channel": "HSBC", "auto_generate": "false"})
    assert res.status_code == 200, res.text
    assert list((TMP / "uploads").iterdir()), "upload should land in the configured upload dir"

    docx = io.BytesIO()
    with zipfile.ZipFile(docx, "w") as archive:
        archive.writestr("word/document.xml", "<w:document><w:body>" + "".join(
            f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in text.split(". ")) + "</w:body></w:document>")
    res = ctx["client"].post(
        "/api/documents/upload", headers=ctx["admin"],
        files={"file": ("regression-plan.docx", docx.getvalue(), "application/octet-stream")},
        data={"content_name": "Regression Plan DOCX", "channel": "HSBC", "auto_generate": "false"})
    assert res.status_code == 200, res.text

    assert ctx["client"].post("/api/documents/upload", headers=ctx["admin"],
                              files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 400


# ── Question bank ────────────────────────────────────────────────────────────
def _bank(ctx) -> list:
    res = ctx["client"].get("/api/question-bank", headers=ctx["admin"])
    assert res.status_code == 200, res.text
    return res.json()["questions"]


def test_question_bank_lifecycle(ctx):
    c, h = ctx["client"], ctx["admin"]
    before = len(_bank(ctx))
    assert before > 0
    res = c.post("/api/questions/add", headers=h, json={"policy_id": 0, "channel": "HSBC", "question": {
        "type": "MCQ", "question_type": "MCQ", "prompt": "Regression: what is the grace period?",
        "options": ["15 days", "30 days", "45 days", "60 days"], "answer": "30 days", "marks": 1}})
    assert res.status_code == 200, res.text
    added = next(q for q in _bank(ctx) if q["prompt"] == "Regression: what is the grace period?")
    qid = added["qid"]
    assert added["review_status"] == "Approved" and len(_bank(ctx)) == before + 1

    assert c.put(f"/api/questions/{qid}", json={"answer": "90 days"}, headers=h).status_code == 400
    assert c.put(f"/api/questions/{qid}", json={"answer": "45 days"}, headers=h).status_code == 200
    review = c.post("/api/question-bank/review", json={"items": [{"qid": qid, "review_status": "Rejected"}]}, headers=h)
    assert review.json()["updated"] == 1
    bulk = c.post("/api/question-bank/bulk-update", json={"qids": [qid], "channel": "Canara"}, headers=h)
    assert bulk.json()["updated"] == 1
    edited = next(q for q in _bank(ctx) if q["qid"] == qid)
    assert (edited["answer"], edited["review_status"], edited["channel"]) == ("45 days", "Rejected", "Canara")

    assert c.post("/api/question-bank/delete-bulk", json={"qids": [qid]}, headers=h).json()["deleted"] == 1
    assert len(_bank(ctx)) == before


def test_ai_question_generation_without_llm(ctx):
    """Documented offline behaviour (BUG-06): 503 with a clear message, nothing saved."""
    before = len(_bank(ctx))
    res = ctx["client"].post("/api/questions/generate-batch", headers=ctx["admin"],
                             json={"policy_id": 0, "channel": "HSBC", "count": 2})
    assert res.status_code == 503
    assert len(_bank(ctx)) == before


# ── Tests: compose, take, grade ──────────────────────────────────────────────
def test_compose_take_and_grade(ctx):
    c, admin, learner = ctx["client"], ctx["admin"], ctx["learner"]
    approved = [q for q in _bank(ctx) if q.get("review_status") == "Approved"
                and str(q.get("question_type") or q.get("type")) == "MCQ" and q.get("options")][:2]
    assert len(approved) == 2
    res = c.post("/api/tests/compose", headers=admin, json={
        "title": "Regression Test", "qids": [q["qid"] for q in approved],
        "assigned_users": [ctx["learner_id"]], "pass_percent": 50, "duration_minutes": 10})
    assert res.status_code == 200, res.text
    assessment_id = res.json()["id"]

    window = c.put(f"/api/assessments/{assessment_id}/window", json={"duration_minutes": 15}, headers=admin)
    assert window.status_code == 200, window.text
    assign = c.put(f"/api/assessments/{assessment_id}/assign", json={"user_ids": [ctx["learner_id"]]}, headers=admin)
    assert assign.status_code == 200, assign.text

    paper = c.get(f"/api/assessments/{assessment_id}/questions", params={"user_id": ctx["learner_id"]}, headers=learner)
    assert paper.status_code == 200 and paper.json()["question_count"] == 2

    # BUG-02 regression: the body claims to be the admin; the attempt must go to the caller
    admin_before = _count_attempts(ctx["admin_id"], "assessment")
    learner_before = _count_attempts(ctx["learner_id"], "assessment")
    answers = {"0": approved[0]["answer"], "1": "definitely not an option"}
    submit = c.post("/api/assessments/submit", headers=learner, json={
        "user_id": ctx["admin_id"], "assessment_id": assessment_id, "answers": answers, "duration_seconds": 30})
    assert submit.status_code == 200, submit.text
    result = submit.json()
    assert result["score_percent"] == 50.0 and result["status"] == "Pass"
    assert _count_attempts(ctx["admin_id"], "assessment") == admin_before
    assert _count_attempts(ctx["learner_id"], "assessment") == learner_before + 1

    locked = c.put(f"/api/assessments/{assessment_id}/window", json={"is_locked": 1}, headers=admin)
    assert locked.status_code == 200
    assert c.get(f"/api/assessments/{assessment_id}/questions", headers=learner).status_code == 403
    assert c.delete(f"/api/assessments/{assessment_id}", headers=admin).status_code == 200


def test_proctoring_violation_is_counted(ctx):
    c = ctx["client"]
    res = c.post(f"/api/users/{ctx['learner_id']}/violation", headers=ctx["learner"], json={})
    assert res.status_code == 200, res.text
    # a learner may only report against their own id
    assert c.post(f"/api/users/{ctx['admin_id']}/violation", headers=ctx["learner"], json={}).status_code == 403


# ── Learning progress ────────────────────────────────────────────────────────
def test_progress_and_phases(ctx):
    c, h, uid = ctx["client"], ctx["learner"], ctx["learner_id"]
    assert c.get(f"/api/users/{uid}/phases", params={"channel": ctx["learner_channel"]}, headers=h).status_code == 200
    assert c.get(f"/api/users/{uid}/progress", headers=h).status_code == 200
    assert c.get(f"/api/users/{ctx['admin_id']}/progress", headers=h).status_code == 403


# ── Lead practice & roleplay ─────────────────────────────────────────────────
def test_roleplay_call_offline(ctx):
    c, learner = ctx["client"], ctx["learner"]
    db = SessionLocal()
    try:
        lead_id = db.query(Lead).first().id
    finally:
        db.close()
    assert c.get(f"/api/leads/practice", params={"user_id": ctx["learner_id"]}, headers=learner).status_code == 200
    history = [{"role": "user", "content": "Hello sir, I am calling from Canara HSBC Life about protecting your family."}]
    chat = c.post(f"/api/leads/{lead_id}/chat", json={"message_history": history}, headers=learner)
    assert chat.status_code == 200, chat.text
    assert chat.json().get("source") == "offline"

    admin_before = _count_attempts(ctx["admin_id"], "lead_roleplay")
    learner_before = _count_attempts(ctx["learner_id"], "lead_roleplay")
    history += [{"role": "assistant", "content": "Haan, boliye. I am busy."},
                {"role": "user", "content": "A term plan gives your family cover if something happens to you. "
                                            "What are your current liabilities and who depends on your income?"}]
    evaluation = c.post(f"/api/leads/{lead_id}/evaluate", headers=learner,
                        json={"user_id": ctx["admin_id"], "message_history": history})
    assert evaluation.status_code == 200, evaluation.text
    # BUG-02 regression for roleplay scoring
    assert _count_attempts(ctx["admin_id"], "lead_roleplay") == admin_before
    assert _count_attempts(ctx["learner_id"], "lead_roleplay") == learner_before + 1


# ── Teams ────────────────────────────────────────────────────────────────────
def test_team_lifecycle(ctx):
    c, h = ctx["client"], ctx["admin"]
    res = c.post("/api/admin/teams", json={"name": "Regression Team", "channel": "HSBC"}, headers=h)
    assert res.status_code == 200, res.text
    team_id = res.json()["id"]
    assert any(t["id"] == team_id for t in c.get("/api/admin/teams", headers=h).json())
    members = c.put(f"/api/admin/teams/{team_id}/members", json=[ctx["learner_id"]], headers=h)  # bare list, as app.js sends
    assert members.status_code == 200, members.text
    assert c.delete(f"/api/admin/teams/{team_id}", headers=h).status_code == 200


# ── Reports ──────────────────────────────────────────────────────────────────
def test_reports_offline(ctx):
    c, h = ctx["client"], ctx["admin"]
    assert c.get("/api/reports/executive", headers=h).status_code == 200
    assert c.post("/api/reports/executive/ai-summary", headers=h, json={}).status_code == 200
    assert c.get(f"/api/reports/learner/{ctx['learner_id']}", headers=h).status_code == 200
    assert c.post(f"/api/reports/learner/{ctx['learner_id']}/coaching", headers=h, json={}).status_code == 200
    assert c.get("/api/reports/leaderboard", headers=ctx["learner"]).status_code == 200


# ── Gateway support routes ───────────────────────────────────────────────────
def test_whoami_and_internal_routes(ctx):
    c = ctx["client"]
    me = c.get("/api/auth/me", headers=ctx["learner"])
    assert me.status_code == 200 and me.json()["id"] == ctx["learner_id"] and me.json()["role"] == "sales"
    assert c.get("/api/auth/me").status_code == 401
    # internal routes take only the service token, never a user's (even an admin's)
    assert c.get("/api/internal/policies/6", headers=ctx["admin"]).status_code == 403
    from backend.auth import INTERNAL_TOKEN
    info = c.get("/api/internal/policies/6", headers={"X-Internal-Token": INTERNAL_TOKEN})
    assert info.status_code == 200 and info.json()["id"] == 6


def test_compose_with_questions_supplied_by_the_gateway(ctx):
    question = {"qid": "abc123", "type": "MCQ", "question_type": "MCQ", "prompt": "Supplied question?",
                "options": ["Yes", "No"], "answer": "Yes", "marks": 1, "policy_id": 6}
    res = ctx["client"].post("/api/tests/compose", headers=ctx["admin"], json={
        "title": "Supplied", "qids": ["abc123"], "questions": [question], "assigned_users": [ctx["learner_id"]]})
    assert res.status_code == 200, res.text
    assert res.json()["policy_id"] == 6
    mismatch = ctx["client"].post("/api/tests/compose", headers=ctx["admin"], json={
        "title": "Bad", "qids": ["a", "b"], "questions": [question]})
    assert mismatch.status_code == 400
    ctx["client"].delete(f"/api/assessments/{res.json()['id']}", headers=ctx["admin"])
