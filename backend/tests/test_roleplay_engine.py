"""Comprehensive tests for AI Insurance Sales Roleplay.

Tests:
1. LLM provider abstraction and sequential execution lock.
2. Deterministic dimension scoring formulas and weight constraints.
3. Transcript evidence quote verification against agent messages.
4. Local RAG PDF text extraction, FAISS vector search, and claim verification.
5. Critical misinformation flagging on policy contradictions.
6. Malformed JSON parsing and repair fallbacks.
7. End-to-end API session flow (scenarios, start session, message, end, report, attempts).
"""
import json
import pytest
from fastapi.testclient import TestClient

from backend.main import app, ensure_database
from backend.auth import create_token
from backend.models import RoleplayScenario, RoleplaySession, RoleplayEvaluation
from backend.llm_provider import (
    BaseLLMProvider,
    OllamaProvider,
    CloudLLMProvider,
    parse_and_repair_json,
    LLMError,
)
from backend.rag import get_rag_service, LocalRAGService
from backend.roleplay_engine import (
    calculate_dimension_score,
    verify_quote_in_transcript,
    EMPATHY_WEIGHTS,
    PERSUASION_WEIGHTS,
    PRODUCT_KNOWLEDGE_WEIGHTS,
    DIMENSION_WEIGHTS,
    get_roleplay_engine,
)


# ─── 1. DETERMINISTIC SCORING & WEIGHTS TESTS ─────────────────────────────────

def test_rubric_weights_sum_to_one():
    """Ensure all rubric weights strictly sum to 1.0 (100%)."""
    assert abs(sum(EMPATHY_WEIGHTS.values()) - 1.0) < 1e-5
    assert abs(sum(PERSUASION_WEIGHTS.values()) - 1.0) < 1e-5
    assert abs(sum(PRODUCT_KNOWLEDGE_WEIGHTS.values()) - 1.0) < 1e-5
    assert abs(sum(DIMENSION_WEIGHTS.values()) - 1.0) < 1e-5


def test_calculate_dimension_score_boundaries():
    """Check formula dimension_score = sum(weight * rating / 5 * 100)."""
    # Max ratings (all 5) -> 100.0
    all_fives = {k: 5 for k in EMPATHY_WEIGHTS}
    assert calculate_dimension_score(all_fives, EMPATHY_WEIGHTS) == 100.0

    # Zero ratings (all 0) -> 0.0
    all_zeros = {k: 0 for k in EMPATHY_WEIGHTS}
    assert calculate_dimension_score(all_zeros, EMPATHY_WEIGHTS) == 0.0

    # Mid ratings (all 3) -> 60.0
    all_threes = {k: 3 for k in EMPATHY_WEIGHTS}
    assert calculate_dimension_score(all_threes, EMPATHY_WEIGHTS) == 60.0

    # Weighted calculation test
    custom_ratings = {
        "active_listening": 4,           # 0.25 * 4/5 * 100 = 20.0
        "emotional_acknowledgement": 3,  # 0.20 * 3/5 * 100 = 12.0
        "needs_discovery": 5,            # 0.25 * 5/5 * 100 = 25.0
        "respect_autonomy": 2,           # 0.15 * 2/5 * 100 = 6.0
        "adaptive_responses": 4,         # 0.15 * 4/5 * 100 = 12.0
    }
    # Expected sum = 20.0 + 12.0 + 25.0 + 6.0 + 12.0 = 75.0
    assert calculate_dimension_score(custom_ratings, EMPATHY_WEIGHTS) == 75.0


def test_rating_clamping():
    """Ensure invalid out-of-bounds ratings (>5 or <0) are strictly clamped."""
    out_of_bounds = {k: 10 for k in PERSUASION_WEIGHTS}
    assert calculate_dimension_score(out_of_bounds, PERSUASION_WEIGHTS) == 100.0

    negative = {k: -5 for k in PERSUASION_WEIGHTS}
    assert calculate_dimension_score(negative, PERSUASION_WEIGHTS) == 0.0


# ─── 2. TRANSCRIPT QUOTE VERIFICATION TESTS ───────────────────────────────────

def test_verify_quote_in_transcript():
    """Quotes are matched to the trainee's transcript, exactly or nearly."""
    agent_transcript = [
        "Good morning Priya, I am calling from Canara HSBC Life Insurance.",
        "May I ask what existing cover you currently have in place for your 3 year old daughter?",
        "Standard pure term insurance covers risk without survival returns, but an optional return of premium plan is available.",
    ]

    # Exact or near exact quotes from transcript
    assert verify_quote_in_transcript("May I ask what existing cover you currently have", agent_transcript) is True
    assert verify_quote_in_transcript("return of premium plan is available", agent_transcript) is True

    # Hallucinated quotes that the agent never said
    assert verify_quote_in_transcript("You will double your money in 6 months guaranteed", agent_transcript) is False
    assert verify_quote_in_transcript("I promise no medical tests are ever required", agent_transcript) is False
    assert verify_quote_in_transcript("", agent_transcript) is False


# ─── 3. LOCAL RAG VECTOR SEARCH & CLAIM VERIFICATION TESTS ────────────────────

def test_local_rag_search_and_retrieval():
    """Searching the document index returns chunks with their document and page."""
    rag = get_rag_service()
    assert len(rag.chunks) > 0

    results = rag.search("Section 80C tax deduction limit", top_k=2)
    assert len(results) > 0
    top_doc = results[0]
    assert "doc_name" in top_doc
    assert "page" in top_doc
    assert "text" in top_doc
    assert top_doc["similarity_score"] > 0


def test_claim_verification_supported_and_contradicted():
    """A true claim is supported and a false one is contradicted by the documents."""
    rag = get_rag_service()

    # Trainee statements: one correct tax claim, one demonstrably false suicide claim
    trainee_statements = [
        "Life insurance premiums are eligible for tax deduction under Section 80C up to 1.5 Lakhs per year.",
        "Our term plan fully covers suicide from day one without any 12 month waiting period.",
    ]

    res = rag.verify_trainee_claims(trainee_statements)

    assert len(res["verified_claims"]) >= 1
    assert any("80C" in c["statement"] for c in res["verified_claims"])

    # Incorrect claim must be detected and flagged
    assert len(res["incorrect_claims"]) >= 1
    assert any("suicide" in c["statement"].lower() for c in res["incorrect_claims"])
    assert res["critical_misinformation_flag"] is True


def test_claim_verification_unverified_claims():
    """A claim the documents say nothing about is marked unverified."""
    rag = get_rag_service()
    trainee_statements = [
        "Our plan covers alien abduction and spaceship collisions with 5 crore bonus.",
    ]
    res = rag.verify_trainee_claims(trainee_statements)
    # This should be categorized as unverified
    assert len(res["unverified_claims"]) >= 1


# ─── 4. MALFORMED JSON REPAIR TESTS ───────────────────────────────────────────

def test_parse_and_repair_json():
    # Valid JSON
    """Model output is parsed as JSON even inside code fences or with small errors."""
    raw_valid = '{"score": 85, "feedback": "Good job"}'
    assert parse_and_repair_json(raw_valid) == {"score": 85, "feedback": "Good job"}

    # JSON wrapped in markdown code fence
    markdown_fence = '```json\n{"score": 90, "strengths": ["Clear tone"]}\n```'
    assert parse_and_repair_json(markdown_fence) == {"score": 90, "strengths": ["Clear tone"]}

    # Trailing commas
    trailing_comma = '{"score": 75, "items": ["a", "b",],}'
    parsed = parse_and_repair_json(trailing_comma)
    assert parsed is not None
    assert parsed.get("score") == 75

    # Completely invalid text
    invalid = "I am an AI and I cannot produce JSON today."
    assert parse_and_repair_json(invalid) is None


# ─── 5. LLM PROVIDER ABSTRACTION TESTS ────────────────────────────────────────

def test_cloud_provider_disabled_in_mvp():
    """The cloud provider is switched off and raises LLMError."""
    cloud = CloudLLMProvider("gemini")
    assert cloud.provider_name == "gemini"
    assert cloud.active_model == "none"

    # Must raise LLMError when called
    with pytest.raises(LLMError):
        import asyncio
        asyncio.run(cloud.generate_chat([{"role": "user", "content": "hi"}]))


# ─── 6. END-TO-END API ROLEPLAY SESSION TESTS ─────────────────────────────────

def test_api_roleplay_endpoints():
    """The roleplay API runs a full session: start, messages, end and report."""
    ensure_database()
    user = type("MockUser", (), {"id": 1, "role": "sales"})()
    token = create_token(user)

    client = TestClient(app)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Health check
    res_health = client.get("/api/roleplay/health")
    assert res_health.status_code == 200
    assert "active_model" in res_health.json()

    # 2. List scenarios
    res_scenarios = client.get("/api/roleplay/scenarios", headers=headers)
    assert res_scenarios.status_code == 200
    scenarios = res_scenarios.json()
    assert len(scenarios) >= 4
    s1 = scenarios[0]
    assert "customer_name" in s1
    assert "difficulty" in s1
    assert "objections" in s1
    assert "learning_objectives" in s1

    # 3. Start session
    res_start = client.post("/api/roleplay/sessions", json={"scenario_id": s1["id"]}, headers=headers)
    assert res_start.status_code == 200
    sess_data = res_start.json()
    session_id = sess_data["session_id"]
    assert session_id > 0
    assert "initial_message" in sess_data

    # 4. End session with evaluation
    # A call under 100 learner words is not scored, and stays open
    res_short = client.post(f"/api/roleplay/sessions/{session_id}/end", json={"duration_seconds": 95}, headers=headers)
    assert res_short.status_code == 400 and "100 words" in res_short.json()["detail"]
    from backend import roleplay_routes
    from backend.database import SessionLocal
    from backend.models import RoleplayMessage
    db = SessionLocal()
    try:
        db.add(RoleplayMessage(session_id=session_id, role="trainee", order_index=1,
                               content="I understand you are busy, so I will be brief. " * 12))
        db.commit()
    finally:
        db.close()
    # roleplay-service unreachable here: the call is scored by this engine's own evaluator
    service_url, roleplay_routes.ROLEPLAY_SERVICE_URL = roleplay_routes.ROLEPLAY_SERVICE_URL, "http://127.0.0.1:9"
    try:
        res_end = client.post(f"/api/roleplay/sessions/{session_id}/end", json={"duration_seconds": 95}, headers=headers)
    finally:
        roleplay_routes.ROLEPLAY_SERVICE_URL = service_url
    assert res_end.status_code == 200
    end_data = res_end.json()
    report = end_data["report"]
    assert 0 <= report["overall_score"] <= 100
    assert 0 <= report["empathy_score"] <= 100
    assert 0 <= report["persuasion_score"] <= 100
    assert 0 <= report["product_knowledge_score"] <= 100
    assert "empathy_breakdown" in report
    assert "persuasion_breakdown" in report
    assert "product_breakdown" in report
    assert "verified_claims" in report

    # 5. Get report
    res_report = client.get(f"/api/roleplay/sessions/{session_id}/report", headers=headers)
    assert res_report.status_code == 200
    retrieved_rep = res_report.json()
    assert retrieved_rep["session_id"] == session_id
    assert retrieved_rep["overall_score"] == report["overall_score"]

    # 6. List attempts
    res_attempts = client.get(f"/api/roleplay/attempts?scenario_id={s1['id']}", headers=headers)
    assert res_attempts.status_code == 200
    attempts = res_attempts.json()
    assert len(attempts) >= 1
    assert attempts[0]["session_id"] == session_id

    # 7. List documents
    res_docs = client.get("/api/roleplay/documents", headers=headers)
    assert res_docs.status_code == 200
    docs = res_docs.json()
    assert len(docs) >= 1
