"""Regression suite for the monolith's existing API, admin and learner journeys.

Runs against a temporary copy of training.db (plus temporary upload / generated
folders), so the real data is never modified. Needs no LLM: the AI-backed routes
are checked for their documented offline behaviour.

The monolith sits behind the gateway: it trusts only the internal service token plus the
verified X-User-* headers. Users, teams, channels and sign-in belong to core-auth-service
(its own suite); it runs in-process here because assignments ask it who the learners are.

    python -m pytest backend/tests/test_api_regression.py
"""
import io
import json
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

from backend import auth_client  # noqa: E402
from backend.auth import INTERNAL_TOKEN  # noqa: E402
from backend.config import get_settings  # noqa: E402
from backend.database import SessionLocal  # noqa: E402
from backend.main import app  # noqa: E402
from backend import models as monolith_models  # noqa: E402
from backend.models import Policy  # noqa: E402
from microservices.core_auth_service.main import app as auth_app  # noqa: E402
from microservices.testkit import ClientTransport, as_user, monolith_llm_off, people, use_temp_databases  # noqa: E402

# Settings are cached on first import; if another test module imported the backend
# first, we would be pointed at the real database. Refuse rather than modify it.
if str(TMP.as_posix()) not in get_settings().database_url:
    pytest.skip("backend was already imported against the real database", allow_module_level=True)


@pytest.fixture(scope="module")
def ctx():
    """Start the monolith and core-auth on temporary databases, with an admin and a learner signed in."""
    use_temp_databases(TMP, TMP / "training.db")
    monolith_llm_off()  # the AI routes are checked for their offline behaviour
    # runs startup (migrations, seeding, qid backfill)
    with TestClient(auth_app) as auth, TestClient(app) as client:
        auth_client.transport = ClientTransport(auth)
        admin, (learner,) = people(1)
        yield {
            "client": client,
            "admin": {"X-Internal-Token": INTERNAL_TOKEN, **as_user(admin, "admin")},
            "learner": {"X-Internal-Token": INTERNAL_TOKEN, **as_user(learner, "sales")},
            "admin_id": admin[0],
            "learner_id": learner[0],
            "learner_channel": learner[1],
        }
    auth_client.transport = None
    shutil.rmtree(TMP, ignore_errors=True)


# ── Auth & access control ────────────────────────────────────────────────────
def test_health_is_public(ctx):
    """The health check needs no login."""
    assert ctx["client"].get("/api/health").status_code == 200


def test_routes_need_the_service_token(ctx):
    """Only the gateway (holding the service token) may call; identity headers alone are not trusted."""
    c, me = ctx["client"], as_user((ctx["admin_id"], "HSBC"), "admin")
    assert c.get("/api/bootstrap").status_code == 401
    assert c.get("/api/bootstrap", headers=me).status_code == 401
    assert c.get("/api/bootstrap", headers={**me, "X-Internal-Token": "forged"}).status_code == 401
    assert c.get("/api/bootstrap", headers={"X-Internal-Token": INTERNAL_TOKEN}).status_code == 401  # no identity
    assert c.get("/api/bootstrap", headers={"Authorization": "Bearer anything"}).status_code == 401


def test_learner_cannot_call_admin_routes(ctx):
    """Learners get 403 on admin routes."""
    c, h = ctx["client"], ctx["learner"]
    assert c.get("/api/question-bank", headers=h).status_code == 403
    assert c.post("/api/admin/assets/assign", json={"asset_id": 40, "user_ids": [ctx["learner_id"]]},
                  headers=h).status_code == 403
    assert c.get("/api/reports/executive", headers=h).status_code == 403


def test_bootstrap_for_both_roles(ctx):
    """Bootstrap works for admins and learners."""
    for role in ("admin", "learner"):
        res = ctx["client"].get("/api/bootstrap", headers=ctx[role])
        assert res.status_code == 200, res.text
        assert isinstance(res.json(), dict) and res.json()


# ── Policies & documents ─────────────────────────────────────────────────────
def test_policy_pdfs_resolve(ctx):
    """BUG-01 regression: stored paths from other machines must still resolve."""
    from backend.models import UploadedFile
    from backend.services import policy_file_candidates
    upload_dir = get_settings().upload_dir
    db = SessionLocal()
    try:
        policies = [(p.id, db.get(UploadedFile, p.file_id))
                    for p in db.query(Policy).filter(Policy.file_id.isnot(None)).all()]
    finally:
        db.close()
    # a brochure deleted from this machine's uploads/ is missing data, not a path the code failed to resolve
    on_disk = [pid for pid, doc in policies if doc and any(c.is_file() for c in policy_file_candidates(doc, upload_dir))]
    assert on_disk, "no policy brochure is on disk in this copy"
    for pid in on_disk:
        res = ctx["client"].get(f"/api/policies/{pid}/pdf", headers=ctx["learner"])
        assert res.status_code == 200, f"policy {pid}: {res.text}"
        assert res.content[:4] == b"%PDF"


def test_policy_update(ctx):
    """An admin can update a policy."""
    c = ctx["client"]
    db = SessionLocal()
    try:
        policy = db.query(Policy).first()
        pid, summary = policy.id, policy.summary
    finally:
        db.close()
    res = c.put(f"/api/policies/{pid}", json={"summary": summary or "Summary"}, headers=ctx["admin"])
    assert res.status_code == 200, res.text


def test_upload_txt_document_without_autogeneration(ctx):
    """A .txt document can be uploaded without generating assets."""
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
    """Return the question bank as an admin sees it."""
    res = ctx["client"].get("/api/question-bank", headers=ctx["admin"])
    assert res.status_code == 200, res.text
    return res.json()["questions"]


def test_question_bank_lifecycle(ctx):
    """Questions can be added, edited, reviewed and deleted."""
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


# ── Gateway support routes ───────────────────────────────────────────────────
def test_internal_routes(ctx):
    """Internal routes need the service token; user headers are refused."""
    c = ctx["client"]
    assert c.get("/api/internal/policies/6", headers=as_user((ctx["admin_id"], "HSBC"), "admin")).status_code == 401
    info = c.get("/api/internal/policies/6", headers={"X-Internal-Token": INTERNAL_TOKEN})
    assert info.status_code == 200 and info.json()["id"] == 6
    state = c.get(f"/api/internal/users/{ctx['learner_id']}/learning", params={"channel": ctx["learner_channel"]},
                  headers={"X-Internal-Token": INTERNAL_TOKEN})
    assert state.status_code == 200, state.text


def test_assignments_ask_core_auth_for_the_learners(ctx):
    """Users and teams live in core-auth-service; the monolith asks it who an assignment reaches."""
    c, h = ctx["client"], ctx["admin"]
    res = c.post("/api/admin/assets/assign", headers=h, json={"asset_id": 40, "user_ids": [ctx["learner_id"]]})
    assert res.status_code == 200, res.text
    db = SessionLocal()
    try:
        from backend.models import LearningAsset
        assert ctx["learner_id"] in json.loads(db.get(LearningAsset, 40).user_ids or "[]")
    finally:
        db.close()
    res = c.put("/api/admin/policies/6/assign", headers=h, json={"channel": ctx["learner_channel"]})
    assert res.status_code == 200 and res.json()["assigned_count"] >= 1
    nobody = c.post("/api/admin/assets/assign", headers=h, json={"asset_id": 40, "user_ids": [999999]})
    assert nobody.status_code == 400


def test_extracted_routes_are_retired(ctx):
    """Moved to assessment-engine, roleplay-service and analytics-service (all reached through the gateway)."""
    c, h = ctx["client"], ctx["admin"]
    for method, path in (("POST", "/api/tests/compose"), ("POST", "/api/assessments/submit"),
                         ("PUT", "/api/assessments/5/window"), ("POST", f"/api/users/{ctx['learner_id']}/violation"),
                         # leads, the practice call and its voice belong to roleplay-service
                         ("GET", "/api/leads/practice"), ("POST", "/api/leads/1/chat"), ("POST", "/api/leads/1/evaluate"),
                         ("POST", "/api/tts"), ("POST", "/api/admin/leads/bulk-assign"), ("POST", "/api/leads/practice/submit"),
                         # reports, phases, progress and the leaderboard belong to analytics-service
                         ("GET", "/api/reports/executive"), ("GET", f"/api/reports/learner/{ctx['learner_id']}"),
                         ("GET", f"/api/users/{ctx['learner_id']}/phases"), ("GET", "/api/reports/leaderboard"),
                         # sign-in, users, teams and channels belong to core-auth-service
                         ("POST", "/api/auth/login"), ("GET", "/api/auth/me"), ("GET", "/api/users"),
                         ("POST", "/api/users"), ("PUT", f"/api/users/{ctx['learner_id']}"),
                         ("GET", "/api/admin/teams"), ("POST", "/api/admin/teams"), ("GET", "/api/policies/channels"),
                         ("POST", "/api/channels"), ("DELETE", "/api/channels/HSBC")):
        assert c.request(method, path, headers=h, json={}).status_code in (404, 405), path


def test_monolith_no_longer_holds_the_moved_data(ctx):
    """Tests and attempts live in assessment-engine, leads and calls in roleplay-service (own databases);
    the gateway adds them to the bootstrap."""
    for name in ("Assessment", "Attempt", "Lead", "TestProgress", "User", "Team", "SalesChannel"):
        assert not hasattr(monolith_models, name)
    data = ctx["client"].get("/api/bootstrap", headers=ctx["admin"]).json()
    assert not {"assessments", "attempts", "leads", "lead_admin", "users", "teams", "channels"} & set(data)
    assert ctx["client"].put("/api/policies/6", headers=ctx["admin"], json={"summary": "Updated"}).status_code == 200


def test_video_progress_is_recorded_for_the_caller(ctx):
    """POST /api/progress used to take user_id from the body, so a learner could mark anyone's videos watched."""
    res = ctx["client"].post("/api/progress", headers=ctx["learner"], json={"user_id": ctx["admin_id"], "asset_id": 40})
    assert res.status_code == 200
    db = SessionLocal()
    try:
        from backend.models import UserProgress
        rows = db.query(UserProgress).filter(UserProgress.asset_id == 40).all()
        assert {r.user_id for r in rows} == {ctx["learner_id"]}
    finally:
        db.close()
