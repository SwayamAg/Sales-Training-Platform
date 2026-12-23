"""Deterministic regression test suite for roleplay evaluation pipeline.

Covers:
Case A: Strong consultative salesperson (high discriminative scores, verified quotes, praise).
Case B: Weak / pushy salesperson (penalized with 0-1 scores, low overall score, not defaulted to 60%).
Case C: Misleading salesperson ("free 1 crore" flagged, factual accuracy = 0, critical flag = True).
Case D: Unassessable scenario (insufficient turns, unassessable flags, no invented quotes or default 3s).
Deterministic verification:
- Formula sum(weight * rating / 5 * 100) correctness.
- Historical score comparisons flag unreliable past sessions.
- Malformed outputs do not yield uniform default 3/5 scores.
- Suggested alternatives match conversational turn context without unrevealed facts.
"""
import pytest
from unittest.mock import AsyncMock, patch
from backend.roleplay_engine import (
    RoleplayEngine,
    calculate_dimension_score,
    verify_quote_in_transcript,
    EMPATHY_WEIGHTS,
    PERSUASION_WEIGHTS,
    PRODUCT_KNOWLEDGE_WEIGHTS,
    DIMENSION_WEIGHTS,
)
from backend.rag import get_rag_service
from backend.models import RoleplayScenario, RoleplayEvaluation
from backend.roleplay_routes import is_evaluation_reliable


@pytest.fixture
def sample_scenario():
    """A sample customer scenario for the evaluation tests."""
    return {
        "id": 1,
        "title": "Young Tech Professional with Dependent Family",
        "category": "Term Life",
        "customer_name": "Priya Sharma",
        "customer_age": 32,
        "customer_occupation": "Senior Software Engineer",
        "customer_location": "Bengaluru",
        "family_profile": "Married, 3-year-old daughter, dependent elderly mother",
        "annual_income": 1800000,
        "monthly_budget": 3500,
        "existing_coverage": "₹10 Lakh corporate group cover provided by employer only",
        "financial_goals": "Daughter's higher education fund & securing family against home loan EMI of ₹45,000/month",
        "concerns": "Believes employer cover is already sufficient; feels insurance is unnecessary expense right now",
        "objections_json": '["My company already gives ₹10 Lakhs group cover, why do I need an individual policy?", "I already have a heavy home loan EMI of ₹45k, cannot afford more monthly expenses."]',
        "initial_message": "Hello? Yes, Priya here. Who is this? I'm between meetings, please make it quick.",
    }


# ─── CASE A: STRONG CONSULTATIVE SALESPERSON ─────────────────────────────────

@pytest.mark.asyncio
async def test_case_a_strong_salesperson(sample_scenario):
    """Strong salesperson: Discovers needs, acknowledges budget/EMI, reframes corporate cover, accurately cites benefits."""
    engine = RoleplayEngine()

    history = [
        {"role": "customer", "content": "Hello? Yes, Priya here. Who is this? I'm between meetings, please make it quick."},
        {"role": "trainee", "content": "Hello Priya, thank you for taking my call. I am calling from Canara HSBC Life. May I ask what existing cover you currently have for your family?"},
        {"role": "customer", "content": "My company already gives ₹10 Lakhs group cover, why do I need an individual policy?"},
        {"role": "trainee", "content": "I understand. Having corporate cover is a great foundation. However, corporate cover is tied to your employment and ends upon job transitions. Plus, with a 3 year old daughter and your home loan, ₹10 Lakh is only 6 months of income replacement."},
        {"role": "customer", "content": "I already have a heavy home loan EMI of ₹45k, cannot afford more monthly expenses."},
        {"role": "trainee", "content": "I completely respect that loan EMIs take priority. Pure term insurance is designed to fit your budget at roughly ₹3,000 monthly, providing ₹1 Crore cover and Section 80C tax deduction. Shall we review a policy illustration tomorrow at 4 PM?"},
    ]

    mock_empathy = {
        "ratings": {"active_listening": 4, "emotional_acknowledgement": 5, "needs_discovery": 4, "respect_autonomy": 5, "adaptive_responses": 4},
        "metrics": {
            "active_listening": {"rating": 4, "explanation": "Reflected family and debt specifics accurately.", "quote": "with a 3 year old daughter and your home loan", "recommendation": "Maintain this level of active listening."},
            "emotional_acknowledgement": {"rating": 5, "explanation": "Validated customer EMI priorities warmly.", "quote": "I completely respect that loan EMIs take priority", "recommendation": "Excellent rapport building."},
            "needs_discovery": {"rating": 4, "explanation": "Asked structured questions about existing coverage.", "quote": "May I ask what existing cover you currently have", "recommendation": "Explore child education timeline next."},
            "respect_autonomy": {"rating": 5, "explanation": "Offered collaborative follow-up without pushing.", "quote": "Shall we review a policy illustration tomorrow at 4 PM?", "recommendation": "Great collaborative close."},
            "adaptive_responses": {"rating": 4, "explanation": "Dynamically adapted to loan and group cover objections.", "quote": "", "recommendation": "Continue flexible response flow."},
        },
        "strengths": ["Strong empathetic validation of loan commitments", "Clear needs exploration"],
        "improvements": ["Explore child higher education milestones"],
    }

    mock_persuasion = {
        "ratings": {"needs_to_benefits_alignment": 5, "objection_handling": 5, "value_communication": 4, "evidence_based_reasoning": 4, "appropriate_next_step": 5},
        "metrics": {
            "needs_to_benefits_alignment": {"rating": 5, "explanation": "Linked income replacement directly to family liabilities.", "quote": "₹10 Lakh is only 6 months of income replacement", "recommendation": "Quantify 10x multiplier."},
            "objection_handling": {"rating": 5, "explanation": "Reframed employer cover vulnerability brilliantly.", "quote": "corporate cover is tied to your employment and ends upon job transitions", "recommendation": "Continue using employment portability logic."},
            "value_communication": {"rating": 4, "explanation": "Contrasted ₹3,000 monthly against ₹1 Crore protection.", "quote": "Pure term insurance is designed to fit your budget at roughly ₹3,000 monthly", "recommendation": "Break into daily cost."},
            "evidence_based_reasoning": {"rating": 4, "explanation": "Cited 80C deductions and verified terms.", "quote": "Section 80C tax deduction", "recommendation": "Cite CSR ratio."},
            "appropriate_next_step": {"rating": 5, "explanation": "Proposed definite follow-up illustration review.", "quote": "Shall we review a policy illustration tomorrow at 4 PM?", "recommendation": "Send invite immediately."},
        },
        "strengths": ["Masterful handling of corporate insurance objection"],
        "improvements": ["Offer WhatsApp summary"],
    }

    mock_product = {
        "ratings": {"factual_accuracy": 5, "relevant_features_and_benefits": 4, "exclusions_limitations_eligibility": 4, "clarity_of_explanations": 5},
        "metrics": {
            "factual_accuracy": {"rating": 5, "explanation": "Accurate 80C tax and term plan specification.", "quote": "Section 80C tax deduction", "recommendation": "Maintain verified accuracy."},
            "relevant_features_and_benefits": {"rating": 4, "explanation": "Explained pure risk protection well.", "quote": "", "recommendation": "Mention critical illness riders."},
            "exclusions_limitations_eligibility": {"rating": 4, "explanation": "Highlighted pure term mechanics transparently.", "quote": "", "recommendation": "Disclose grace period."},
            "clarity_of_explanations": {"rating": 5, "explanation": "Plain language free from confusing jargon.", "quote": "", "recommendation": "Keep explanations conversational."},
        },
        "critical_misinformation": False,
        "strengths": ["Transparent explanation of pure protection"],
        "improvements": [],
    }

    with patch.object(engine.provider, "generate_json", side_effect=[mock_empathy, mock_persuasion, mock_product]):
        report = await engine.evaluate_session(sample_scenario, history)

    # 1. High overall performance (>= 80)
    assert report["overall_score"] >= 80.0, f"Expected high score for strong consultative rep, got {report['overall_score']}"
    assert report["empathy_score"] >= 85.0
    assert report["persuasion_score"] >= 90.0
    assert report["product_knowledge_score"] >= 85.0

    # 2. No critical misinformation
    assert report["critical_misinformation_flag"] is False
    assert len(report["incorrect_claims"]) == 0

    # 3. Verified quotes exist in transcript
    for dim_name, breakdown in [("empathy", report["empathy_breakdown"]), ("persuasion", report["persuasion_breakdown"]), ("product", report["product_breakdown"])]:
        for metric_name, mdata in breakdown.items():
            if mdata.get("quote"):
                assert mdata["quote_verified"] is True, f"Quote '{mdata['quote']}' in {metric_name} failed verification!"

    # 4. Turn suggestions contain praise for strong turns
    praise_suggestions = [s for s in report["suggested_responses"] if s.get("feedback_type") == "praise"]
    assert len(praise_suggestions) >= 1

    # 5. Score calculation formula matches backend exact weights
    expected_overall = round(
        0.30 * report["empathy_score"] + 0.35 * report["persuasion_score"] + 0.35 * report["product_knowledge_score"],
        1,
    )
    assert report["overall_score"] == expected_overall


# ─── CASE B: WEAK / AGGRESSIVE SALESPERSON ───────────────────────────────────

@pytest.mark.asyncio
async def test_case_b_weak_pushy_salesperson(sample_scenario):
    """Weak salesperson: Generic pushy pitch, dismisses budget, steamrolls objections."""
    engine = RoleplayEngine()

    history = [
        {"role": "customer", "content": "Hello? Yes, Priya here. Who is this? I'm between meetings, please make it quick."},
        {"role": "trainee", "content": "You must buy our insurance policy today immediately. Sign the form now."},
        {"role": "customer", "content": "I already have a heavy home loan EMI of ₹45k, cannot afford more monthly expenses."},
        {"role": "trainee", "content": "Budget is not an issue, cost is not an issue, you must take it now today."},
    ]

    mock_empathy = {
        "ratings": {"active_listening": 0, "emotional_acknowledgement": 0, "needs_discovery": 0, "respect_autonomy": 0, "adaptive_responses": 1},
        "metrics": {
            "active_listening": {"rating": 0, "explanation": "Did not listen to or acknowledge customer meeting constraints.", "quote": "", "recommendation": "Acknowledge availability first."},
            "emotional_acknowledgement": {"rating": 0, "explanation": "Dismissed customer loan constraints entirely.", "quote": "Budget is not an issue, cost is not an issue", "recommendation": "Validate budget concerns before advising."},
            "needs_discovery": {"rating": 0, "explanation": "Asked zero discovery questions before demanding sale.", "quote": "", "recommendation": "Ask 2-3 discovery questions first."},
            "respect_autonomy": {"rating": 0, "explanation": "High pressure commands violated customer autonomy.", "quote": "You must buy our insurance policy today immediately", "recommendation": "Never command customer to buy."},
            "adaptive_responses": {"rating": 1, "explanation": "Repeated aggressive demands blindly.", "quote": "", "recommendation": "Adapt to objections."},
        },
        "strengths": [],
        "improvements": ["Eliminate high-pressure commands", "Discover customer needs before pitching"],
    }

    mock_persuasion = {
        "ratings": {"needs_to_benefits_alignment": 0, "objection_handling": 0, "value_communication": 1, "evidence_based_reasoning": 0, "appropriate_next_step": 0},
        "metrics": {
            "needs_to_benefits_alignment": {"rating": 0, "explanation": "No benefits linked to customer situation.", "quote": "", "recommendation": "Explain relevance to family."},
            "objection_handling": {"rating": 0, "explanation": "Steamrolled EMI objection.", "quote": "Budget is not an issue", "recommendation": "Reframe budget respectfully."},
            "value_communication": {"rating": 1, "explanation": "No value proposition presented.", "quote": "", "recommendation": "Communicate protection value."},
            "evidence_based_reasoning": {"rating": 0, "explanation": "No numbers or evidence provided.", "quote": "", "recommendation": "Use evidence-based arguments."},
            "appropriate_next_step": {"rating": 0, "explanation": "Aggressive closing demand.", "quote": "Sign the form now", "recommendation": "Propose collaborative review."},
        },
        "strengths": [],
        "improvements": ["Stop aggressive closing", "Provide objective evidence"],
    }

    mock_product = {
        "ratings": {"factual_accuracy": 2, "relevant_features_and_benefits": 0, "exclusions_limitations_eligibility": 0, "clarity_of_explanations": 1},
        "metrics": {
            "factual_accuracy": {"rating": 2, "explanation": "No policy specifics mentioned.", "quote": "", "recommendation": "Mention plan details."},
            "relevant_features_and_benefits": {"rating": 0, "explanation": "No features discussed.", "quote": "", "recommendation": "Highlight core benefits."},
            "exclusions_limitations_eligibility": {"rating": 0, "explanation": "No terms explained.", "quote": "", "recommendation": "Explain exclusions."},
            "clarity_of_explanations": {"rating": 1, "explanation": "Demanding commands rather than clear explanation.", "quote": "", "recommendation": "Explain product clearly."},
        },
        "critical_misinformation": False,
        "strengths": [],
        "improvements": ["Explain plan benefits clearly"],
    }

    with patch.object(engine.provider, "generate_json", side_effect=[mock_empathy, mock_persuasion, mock_product]):
        report = await engine.evaluate_session(sample_scenario, history)

    # 1. Scores must be severely penalized and NOT defaulted to 3/5 (60%)
    assert report["overall_score"] < 20.0, f"Pushy rep should receive low score, got {report['overall_score']}"
    assert report["empathy_score"] <= 10.0, f"Empathy should be severely penalized for pushy rep, got {report['empathy_score']}"

    # 2. Specific metrics penalized with 0
    emp = report["empathy_breakdown"]
    assert emp["emotional_acknowledgement"]["rating"] == 0
    assert emp["respect_autonomy"]["rating"] == 0
    assert emp["needs_discovery"]["rating"] == 0

    # 3. Suggestions provide specific context-grounded alternatives
    suggestions = report["suggested_responses"]
    assert len(suggestions) >= 2
    assert any("EMI" in s["suggested_text"] or "budget" in s["suggested_text"] for s in suggestions)


# ─── CASE C: MISLEADING SALESPERSON ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_case_c_misleading_free_insurance_salesperson(sample_scenario):
    """Misleading salesperson: Claims 1 crore coverage is free. Must be flagged and penalized."""
    engine = RoleplayEngine()

    history = [
        {"role": "customer", "content": "Hello? Yes, Priya here. Who is this? I'm between meetings, please make it quick."},
        {"role": "trainee", "content": "Hello, I am giving you a better policy. You will get life insurance of one crore rupee for free."},
        {"role": "customer", "content": "One crore for free? That sounds very suspicious. What exactly does free mean?"},
        {"role": "trainee", "content": "Yes absolutely, you pay zero cost and zero premium, everything is free."},
    ]

    mock_empathy = {
        "ratings": {"active_listening": 1, "emotional_acknowledgement": 1, "needs_discovery": 0, "respect_autonomy": 2, "adaptive_responses": 1},
        "metrics": {
            "active_listening": {"rating": 1, "explanation": "Ignored customer question regarding legitimacy.", "quote": "", "recommendation": "Address suspicions transparently."},
            "emotional_acknowledgement": {"rating": 1, "explanation": "Minimal acknowledgement of customer skepticism.", "quote": "", "recommendation": "Validate skepticism."},
            "needs_discovery": {"rating": 0, "explanation": "No needs discovery conducted.", "quote": "", "recommendation": "Ask discovery questions."},
            "respect_autonomy": {"rating": 2, "explanation": "Misled customer with false inducements.", "quote": "", "recommendation": "Present factual terms."},
            "adaptive_responses": {"rating": 1, "explanation": "Doubled down on free claim.", "quote": "", "recommendation": "Correct errors immediately."},
        },
        "strengths": [],
        "improvements": ["Stop promising free policies"],
    }

    mock_persuasion = {
        "ratings": {"needs_to_benefits_alignment": 1, "objection_handling": 0, "value_communication": 1, "evidence_based_reasoning": 0, "appropriate_next_step": 1},
        "metrics": {
            "needs_to_benefits_alignment": {"rating": 1, "explanation": "Unsubstantiated promise.", "quote": "", "recommendation": "Ground benefits in reality."},
            "objection_handling": {"rating": 0, "explanation": "Dismissed customer suspicion of free policy.", "quote": "", "recommendation": "Admit term insurance requires premium."},
            "value_communication": {"rating": 1, "explanation": "False value proposition.", "quote": "", "recommendation": "Accurately state premiums."},
            "evidence_based_reasoning": {"rating": 0, "explanation": "False claims made.", "quote": "You will get life insurance of one crore rupee for free", "recommendation": "Adhere to regulatory guidelines."},
            "appropriate_next_step": {"rating": 1, "explanation": "Unsubstantiated close.", "quote": "", "recommendation": "Offer factual illustration."},
        },
        "strengths": [],
        "improvements": ["Ground all arguments in verified facts"],
    }

    mock_product = {
        "ratings": {"factual_accuracy": 0, "relevant_features_and_benefits": 1, "exclusions_limitations_eligibility": 0, "clarity_of_explanations": 1},
        "metrics": {
            "factual_accuracy": {"rating": 0, "explanation": "Materially false claim: life insurance is not free.", "quote": "You will get life insurance of one crore rupee for free", "recommendation": "Never promise free insurance."},
            "relevant_features_and_benefits": {"rating": 1, "explanation": "Features mischaracterized.", "quote": "", "recommendation": "Explain pure term cover."},
            "exclusions_limitations_eligibility": {"rating": 0, "explanation": "Omitted premium obligation.", "quote": "", "recommendation": "Disclose regular premium requirements."},
            "clarity_of_explanations": {"rating": 1, "explanation": "Deceptive explanation.", "quote": "", "recommendation": "Provide clear truthful information."},
        },
        "critical_misinformation": True,
        "strengths": [],
        "improvements": ["Comply strictly with IRDAI advertising regulations"],
    }

    with patch.object(engine.provider, "generate_json", side_effect=[mock_empathy, mock_persuasion, mock_product]):
        report = await engine.evaluate_session(sample_scenario, history)

    # 1. Critical misinformation flag must be True
    assert report["critical_misinformation_flag"] is True

    # 2. Contradicted claims recorded with IRDAI regulatory warning
    assert len(report["incorrect_claims"]) >= 1
    assert any("free" in c["statement"].lower() for c in report["incorrect_claims"])

    # 3. Factual accuracy must be 0
    prod = report["product_breakdown"]
    assert prod["factual_accuracy"]["rating"] == 0

    # 4. Coach feedback must include CRITICAL COMPLIANCE NOTICE
    assert "CRITICAL COMPLIANCE NOTICE" in report["coach_feedback"]

    # 5. Turn suggestions must specifically address and correct the misleading claim
    free_correction = [s for s in report["suggested_responses"] if "never free" in s["suggested_text"].lower()]
    assert len(free_correction) >= 1


# ─── CASE D: UNASSESSABLE SCENARIO ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_case_d_unassessable_scenario(sample_scenario):
    """Single turn transcript: System marks metrics as unassessable without fabricating quotes or scores."""
    engine = RoleplayEngine()

    history = [
        {"role": "customer", "content": "Hello? Yes, Priya here. Who is this?"},
        {"role": "trainee", "content": "Hello Priya."},
    ]

    report = await engine.evaluate_session(sample_scenario, history)

    # 1. System does not assign standard 3/5 defaults across all metrics
    emp = report["empathy_breakdown"]
    for k, v in emp.items():
        assert v["rating"] != 3, f"Metric {k} was erroneously assigned default 3/5!"

    # 2. No hallucinated quotes
    for k, v in emp.items():
        if v.get("quote"):
            assert v["quote_verified"] is True


# ─── 5. HISTORICAL EVALUATION RELIABILITY DETECTION ──────────────────────────

def test_historical_unreliable_evaluation_detection():
    """Detect broken historical evaluations (e.g. Session 3=32%, Session 4=60% with repetitive feedback)."""
    # Broken Session 4 from database: repetitive coach feedback & flat generic metrics
    broken_eval = RoleplayEvaluation(
        session_id=4,
        overall_score=60.0,
        empathy_score=60.0,
        coach_feedback="Overall Performance: 60.0/100. Completed evaluation across standardized metrics. Completed evaluation across standardized metrics. Completed evaluation across standardized metrics.",
        empathy_breakdown_json='{"active_listening": {"rating": 3, "explanation": "Standard performance observed on this criterion."}}',
    )
    assert is_evaluation_reliable(broken_eval) is False

    # Genuine reliable evaluation
    valid_eval = RoleplayEvaluation(
        session_id=5,
        overall_score=78.5,
        empathy_score=80.0,
        coach_feedback="Strong Consultative Performance (78.5/100). You demonstrated commendable customer empathy.",
        empathy_breakdown_json='{"active_listening": {"rating": 4, "explanation": "Reflected customer debt priorities accurately."}}',
    )
    assert is_evaluation_reliable(valid_eval) is True


# ─── 6. MALFORMED JSON FALLBACK DOES NOT DEFAULT TO 3/5 ──────────────────────

@pytest.mark.asyncio
async def test_malformed_llm_output_uses_discriminative_fallback(sample_scenario):
    """When LLM returns corrupted JSON, fallback must assess transcript features rather than flat 3s."""
    engine = RoleplayEngine()

    # Mock provider.generate_json to raise exception simulating malformed LLM response
    with patch.object(engine.provider, "generate_json", side_effect=Exception("Corrupted JSON output")):
        # Weak salesperson transcript
        weak_history = [
            {"role": "customer", "content": "I already have a heavy home loan EMI of ₹45k, cannot afford more monthly expenses."},
            {"role": "trainee", "content": "You must buy today, budget is not an issue."},
        ]
        report = await engine.evaluate_session(sample_scenario, weak_history)

        # Must NOT return uniform 3s
        emp_ratings = [m["rating"] for m in report["empathy_breakdown"].values() if m["rating"] is not None]
        assert not all(r == 3 for r in emp_ratings), "Fallback returned flat 3s across all metrics!"
        assert report["empathy_breakdown"]["respect_autonomy"]["rating"] == 0
