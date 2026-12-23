"""mcq-gen-service verification suite.

Runs offline: the LLM is disabled (or replaced by a scripted fake), and pdf-service runs
in-process against temporary storage, so neither service's real data is touched.

    python -m pytest microservices/mcq_gen_service/test_service.py
    python microservices/mcq_gen_service/test_service.py
"""
import json
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from microservices.pdf_service import storage as pdf_storage
from microservices.pdf_service.config import settings as pdf_settings
from microservices.pdf_service.main import app as pdf_app

# keyword-only search: these suites test their own service, not pdf-service's embedding models
pdf_settings.embedding_model = pdf_settings.reranker_model = ""
from microservices.common.service_auth import internal_headers  # noqa: E402
from microservices.mcq_gen_service import llm, retrieval, storage
from microservices.mcq_gen_service.config import settings
from microservices.mcq_gen_service.legacy_import import import_legacy
from microservices.mcq_gen_service.main import app

BROCHURE = PROJECT_ROOT / "uploads" / "promise4future-product-brochure-1.pdf"
SPEC_PDF = PROJECT_ROOT / "SUN_7_JUNE.pdf"


def setup_context(tmp: Path) -> dict:
    """Point both services at temp storage, wire mcq -> pdf in-process, upload the sample PDFs."""
    pdf_settings.upload_dir = tmp / "uploads"
    pdf_settings.upload_dir.mkdir()
    pdf_storage.DB_FILE = tmp / "pdf_service.db"
    pdf_storage.init_db()
    settings.db_path = tmp / "mcq_service.db"
    settings.llm_enabled = False
    storage.init_db()
    retrieval.set_transport(httpx.ASGITransport(app=pdf_app))

    pdf_client = TestClient(pdf_app, headers=internal_headers())
    ids = {}
    for name, path in (("brochure", BROCHURE), ("spec", SPEC_PDF)):
        assert path.exists(), f"Sample PDF not found at {path}"
        res = pdf_client.post("/documents/upload", files={"file": (path.name, path.read_bytes(), "application/pdf")})
        assert res.status_code == 201, res.text
        ids[name] = res.json()["document_id"]
    return {"client": TestClient(app, headers=internal_headers()), "tmp": tmp, **ids}


try:
    import pytest

    @pytest.fixture(scope="module")
    def ctx(tmp_path_factory):
        yield setup_context(tmp_path_factory.mktemp("mcq"))
        retrieval.set_transport(None)
except ImportError:  # running as a plain script
    pass


def _generate(ctx, **body):
    """Ask the service to generate questions from the brochure."""
    return ctx["client"].post("/questions/generate", json={"document_id": ctx["brochure"], "channel": "HSBC", **body})


def test_health(ctx):
    """The health check reports pdf-service up and the AI model off."""
    res = ctx["client"].get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["pdf_service_reachable"] is True and data["llm_enabled"] is False


def test_topics_come_from_the_document(ctx):
    """Topics and sections are read from the document."""
    res = ctx["client"].get(f"/documents/{ctx['brochure']}/topics")
    assert res.status_code == 200
    concepts = {c["topic"] for c in res.json()["concepts"]}
    assert {"Free-look Period", "Grace Period", "Policy Loan"} <= concepts
    assert any(s["heading"] == "Key Terms And Conditions" for s in res.json()["sections"])


def test_topic_filter(ctx):
    # runs before the bulk generation tests, which may already use the one grace-period fact
    """A topic filter limits questions to that topic."""
    res = _generate(ctx, count=2, types=["MCQ", "Scenario"], topics=["grace period"], engine="template")
    assert res.status_code == 201, res.text
    questions = res.json()["questions"]
    assert len(questions) == 2 and {q["topic"] for q in questions} == {"Grace Period"}


def test_template_generation_is_grounded(ctx):
    """Template questions of every type cite the brochure and need review."""
    res = _generate(ctx, count=9, types=["MCQ", "TrueFalse", "Scenario"], difficulty="Mixed", engine="template")
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["engine_used"] == "template" and data["added"] == 9
    assert {q["question_type"] for q in data["questions"]} == {"MCQ", "TrueFalse", "Scenario"}
    for q in data["questions"]:
        assert q["status"] == "Needs Review" and q["channel"] == "HSBC" and q["source"] == "template"
        assert q["source_chunk_id"] and q["page_number"] and q["citation_text"]
        assert "Option A is correct" not in json.dumps(q)
        if q["question_type"] == "MCQ":
            assert len(q["options"]) == 4 and q["options"][q["correct_index"]] == q["answer"]
            assert q["answer"] in q["citation_text"]  # the right answer is the brochure's own figure
            assert q["difficulty"] == "Medium"
        elif q["question_type"] == "TrueFalse":
            assert q["options"] == ["True", "False"] and q["difficulty"] == "Easy"
        else:
            assert q["rubric"] and q["ideal_answer"] == q["citation_text"] and q["marks"] == 2


def test_regenerating_never_duplicates(ctx):
    """Generating again skips questions that already exist."""
    res = _generate(ctx, count=9, types=["MCQ", "TrueFalse", "Scenario"], engine="template")
    assert res.status_code == 201, res.text
    assert res.json()["skipped_duplicates"] >= 9
    prompts = [q["prompt"] + q["answer"] for q in ctx["client"].get(
        "/questions", params={"document_id": ctx["brochure"], "limit": 500}).json()["items"]]
    assert len(prompts) == len(set(prompts))


def test_auto_falls_back_to_templates_when_llm_down(ctx):
    """With the model down, 'auto' uses templates and says so."""
    res = _generate(ctx, count=2, types=["MCQ"], engine="auto")
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["engine_used"] == "template"
    assert any("AI service is unavailable" in w for w in data["warnings"])


def test_llm_only_reports_503_when_llm_down(ctx):
    """With the model down, 'llm' answers 503."""
    assert _generate(ctx, count=2, engine="llm").status_code == 503


def test_document_without_policy_facts_is_refused_not_padded(ctx):
    """A document with no policy facts is refused, not filled with made-up questions."""
    res = ctx["client"].post("/questions/generate", json={"document_id": ctx["spec"], "engine": "template"})
    assert res.status_code == 422
    assert "no quantitative policy facts" in res.json()["detail"]


def test_unknown_document(ctx):
    """An unknown document gets 404."""
    res = ctx["client"].post("/questions/generate", json={"document_id": "nope", "engine": "template"})
    assert res.status_code == 404


def test_llm_answers_are_checked_against_their_passage(ctx):
    """A scripted model: one grounded question, one with an invented figure, one citing no passage."""
    async def fake_complete(system, prompt):
        """A fake model reply: one question backed by its passage, others not."""
        passages = dict(re.findall(r'<passage id="(P\d+)"[^>]*>(.*?)</passage>', prompt, re.S))
        label = next(l for l, text in passages.items() if "free-look period of 30 days" in text)
        return json.dumps([
            {"type": "MCQ", "prompt": "How long is the free-look period for this plan?", "topic": "Free-look",
             "options": ["15 days", "30 days", "45 days", "60 days"], "answer": "30 days",
             "source": label, "quote": "within the free-look period of 30 days from the date of receipt"},
            {"type": "MCQ", "prompt": "What is the maximum policy loan amount?", "topic": "Loan",
             "options": ["Rs. 5,00,000", "Rs. 1,00,000", "Rs. 50,000", "Rs. 2,00,000"], "answer": "Rs. 5,00,000",
             "source": label, "quote": "the free-look period of 30 days"},
            {"type": "TrueFalse", "prompt": "The plan offers a free-look period.", "answer": "True",
             "source": "P99", "quote": "free-look period"},
        ])

    original, settings.llm_enabled = llm.complete, True
    llm.complete = fake_complete
    try:
        res = _generate(ctx, count=1, types=["MCQ", "TrueFalse"], topics=["free look period"], engine="llm")
    finally:
        llm.complete, settings.llm_enabled = original, False
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["engine_used"] == "llm" and data["added"] == 1
    q = data["questions"][0]
    assert q["answer"] == "30 days" and q["source"] == "llm" and q["page_number"] == 10
    assert any("2 AI-written question(s) were dropped" in w for w in data["warnings"])


def test_manual_questions_and_editing(ctx):
    """Hand-written questions are checked, saved and editable."""
    client = ctx["client"]
    bad = client.post("/questions", json={"question_type": "MCQ", "prompt": "Pick the grace period",
                                          "options": ["15 days", "30 days"], "answer": "45 days"})
    assert bad.status_code == 400

    res = client.post("/questions", json={"question_type": "MCQ", "prompt": "Pick the monthly-mode grace period",
                                          "options": ["15 days", "30 days", "45 days"], "answer": "b",
                                          "channel": "Canara"}, headers={"X-User-ID": "admin-1"})
    assert res.status_code == 201, res.text
    q = res.json()
    assert q["status"] == "Approved" and q["answer"] == "30 days" and q["correct_index"] == 1 and q["created_by"] == "admin-1"

    edit = client.patch(f"/questions/{q['id']}", json={"options": ["15 days", "30 days", "45 days"], "answer": "15 days"})
    assert edit.status_code == 200 and edit.json()["correct_index"] == 0
    assert client.patch(f"/questions/{q['id']}", json={"answer": "90 days"}).status_code == 400

    rejected = client.patch(f"/questions/{q['id']}/status", json={"status": "Rejected"})
    assert rejected.json()["status"] == "Rejected"
    pending = client.patch(f"/questions/{q['id']}/status", json={"status": "Pending"})  # DDL alias
    assert pending.json()["status"] == "Needs Review"

    assert client.delete(f"/questions/{q['id']}").status_code == 200
    assert client.get(f"/questions/{q['id']}").status_code == 404


def test_listing_bulk_actions_and_legacy_format(ctx):
    """Listing, bulk actions and the legacy format work."""
    client = ctx["client"]
    listing = client.get("/questions", params={"document_id": ctx["brochure"], "status": "Pending", "limit": 3})
    assert listing.status_code == 200
    page = listing.json()
    assert page["total"] > 3 and len(page["items"]) == 3

    ids = [q["id"] for q in page["items"]]
    assert client.post("/questions/bulk-update", json={"ids": ids, "status": "Approved", "channel": "Agency"}).json()["updated"] == 3
    approved = client.get("/questions", params={"channel": "Agency", "status": "Approved"}).json()
    assert approved["total"] == 3

    legacy = client.get("/questions", params={"channel": "Agency", "format": "legacy"}).json()["items"]
    assert all(item["review_status"] == "Approved" and item["qid"] for item in legacy)
    true_false = [i for i in legacy if i.get("format") == "TrueFalse"]
    assert all(i["type"] == "MCQ" and i["options"] == ["True", "False"] for i in true_false)

    assert client.post("/questions/delete-bulk", json={"ids": ids}).json()["deleted"] == 3


def test_lookup_keeps_order_and_reports_missing(ctx):
    """Lookup keeps the order asked and lists unknown ids."""
    client = ctx["client"]
    ids = [q["id"] for q in client.get("/questions", params={"limit": 2}).json()["items"]]
    res = client.post("/questions/lookup", json={"ids": [ids[1], "nope", ids[0]], "format": "legacy"}).json()
    assert [q["id"] for q in res["items"]] == [ids[1], ids[0]] and res["missing"] == ["nope"]
    assert all("review_status" in q for q in res["items"])


def _legacy_db(path: Path) -> Path:
    """Create a small monolith database with an old question bank."""
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE policies (id INTEGER PRIMARY KEY, title TEXT)")
    conn.execute("CREATE TABLE learning_assets (id INTEGER PRIMARY KEY, policy_id INTEGER, asset_type TEXT, body TEXT)")
    conn.execute("INSERT INTO policies VALUES (4, 'Promise2Protect')")
    bank = [
        {"qid": "52_0", "type": "MCQ", "question_type": "MCQ", "prompt": "Minimum entry age?", "options": ["18", "21", "25", "30"],
         "answer": "18", "review_status": "Approved", "channel": "HSBC", "difficulty": "Easy", "topic": "Eligibility"},
        {"qid": "52_1", "type": "MCQ", "question_type": "MCQ", "format": "TrueFalse", "prompt": "Grace period is 30 days.",
         "options": ["True", "False"], "answer": "True", "review_status": "Needs Review", "channel": "HSBC"},
        {"qid": "52_2", "type": "Short Answer", "question_type": "Short Answer", "prompt": "Explain the death benefit.",
         "answer": "Higher of sum assured or 105% of premiums", "rubric": ["sum assured", "105%"], "review_status": "Approved", "channel": "HSBC"},
        {"qid": "52_3", "type": "MCQ", "question_type": "MCQ", "prompt": "Which of the following best describes the objective: x?",
         "options": ["Option A is correct", "Option B is incorrect", "Option C is incorrect", "Option D is incorrect"],
         "answer": "Option A is correct", "review_status": "Approved", "channel": "HSBC"},
        {"qid": "52_4", "type": "MCQ", "question_type": "MCQ", "prompt": "Broken question", "options": ["a", "b"], "answer": "c"},
    ]
    conn.execute("INSERT INTO learning_assets VALUES (52, 4, 'question_bank', ?)", (json.dumps(bank),))
    conn.commit()
    conn.close()
    return path


def test_legacy_import(ctx):
    """Old question banks are imported once, skipping placeholders and invalid questions."""
    db = _legacy_db(ctx["tmp"] / "training.db")
    dry = import_legacy(db, dry_run=True)
    assert dry["imported"] == 3 and storage.QuestionStorage.get("52_0") is None

    settings.legacy_db_path = db
    first = ctx["client"].post("/admin/import-legacy", json={}).json()
    assert (first["scanned"], first["imported"], first["skipped_placeholders"], first["invalid"]) == (5, 3, 1, 1)
    again = ctx["client"].post("/admin/import-legacy", json={}).json()
    assert again["imported"] == 0 and again["already_present"] == 3

    by_old_id = ctx["client"].get("/questions/52_1").json()
    assert by_old_id["question_type"] == "TrueFalse" and by_old_id["status"] == "Needs Review"
    short = ctx["client"].get("/questions/52_2").json()
    assert short["question_type"] == "Short Answer" and short["policy_title"] == "Promise2Protect"
    assert ctx["client"].post("/admin/import-legacy", json={"db_path": "../../outside.db"}).status_code == 400


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in list(globals().items()) if name.startswith("test_") and callable(fn)]
    with tempfile.TemporaryDirectory() as tmp:
        context = setup_context(Path(tmp))
        print("=" * 60 + "\nRUNNING MCQ-GEN-SERVICE VERIFICATION SUITE\n" + "=" * 60)
        for name, fn in tests:
            fn(context)
            print(f"[PASS] {name}")
        retrieval.set_transport(None)
    print(f"\nALL {len(tests)} MCQ-GEN-SERVICE TESTS PASSED\n" + "=" * 60)


def test_only_the_gateway_may_call(ctx):
    """SEC-13: this service used to answer anyone on the machine, with CORS open to every origin."""
    bare = TestClient(app)
    assert bare.get("/health").status_code == 200
    assert bare.get("/questions").status_code == 401
    assert bare.get("/questions", headers={"X-Internal-Token": "guess"}).status_code == 401
    assert "access-control-allow-origin" not in bare.get("/health", headers={"Origin": "https://evil.example"}).headers


def test_scenarios_are_situations_and_blanks_are_their_own_type():
    from microservices.grounding.facts import Fact
    from microservices.mcq_gen_service.generator import template_candidates
    from microservices.mcq_gen_service.questions import normalize_question as norm
    facts = [Fact("The revival period is 5 years from the due date of first unpaid premium.", "5 years", "years", 5,
                  "Policy Revival", 4, "c1", "", ["3 years"]),
             Fact("Revival needs payment of unpaid premiums within 2 years for no medical.", "2 years", "years", 2,
                  "Policy Revival", 4, "c1", "", ["1 years"])]
    out = [norm(q) for q in template_candidates(facts, ["Scenario", "FillBlank"], "Plan X")]
    scenarios = [q for q in out if q["question_type"] == "Scenario"]
    blanks = [q for q in out if q["question_type"] == "FillBlank"]
    assert len(scenarios) == 1  # one situation per topic
    assert "_____" not in scenarios[0]["prompt"] and "?" in scenarios[0]["prompt"]
    assert scenarios[0]["rubric"][0] == "5 years" and scenarios[0]["marks"] == 2
    assert blanks and all(q["prompt"].count("_____") == 1 and q["marks"] == 1 for q in blanks)
    with pytest.raises(ValueError):
        norm({"question_type": "Scenario", "prompt": 'Explain this: "Revival period is _____."', "rubric": ["5 years"]})
