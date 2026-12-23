"""Grounded practice-call scorecard (scorecard.py, claims.py): no network.

The brochure is a few real passages from the Promise4Future brochure; pdf-service's hybrid search is
replaced by a keyword search over them, and the LLM is either off or a scripted fake.

    python -m pytest microservices/roleplay_service/test_scorecard.py
"""
import asyncio
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from microservices.grounding import llm  # noqa: E402
from microservices.grounding.facts import extract_facts  # noqa: E402
from microservices.grounding.retrieval import rank_chunks  # noqa: E402
from microservices.roleplay_service import calls, claims, scorecard  # noqa: E402
from microservices.roleplay_service.config import settings  # noqa: E402
from microservices.roleplay_service.models import Lead  # noqa: E402
from microservices.roleplay_service.policy_docs import Grounding  # noqa: E402

PASSAGES = [
    (2, "Death Benefit: Higher of Sum Assured on Death plus accrued Annual Bonuses, if any, subject to minimum of "
        "Surrender Value payable, or 105% of the Total Premiums Paid till the date of death. On payment of this "
        "benefit, the Policy will terminate."),
    (2, "Maturity Benefit: Guaranteed Sum Assured on Maturity plus Guaranteed Loyalty Addition plus accrued Annual "
        "Bonuses, if any, plus Final Bonus, if any, payable at the end of the policy term."),
    (3, "Sum Assured on Death is the amount that is higher of the Guaranteed Sum Assured on Maturity or 11 times the "
        "Annualized Premium. Guaranteed Loyalty Addition is an amount equal to 25% of the Guaranteed Sum Assured on "
        "Maturity."),
    (3, "The minimum premium is Rs. 24,000 a year in the yearly mode and Rs. 3,240 in the monthly mode. The premium "
        "payment term can be 7, 10 or 12 years."),
    (1, "Bonuses are not guaranteed and will be dependent on the Company's experience in the With-Profit fund. Annual "
        "Bonus and Interim Annual Bonus at 4% and 8% are not guaranteed and are presented for illustration only."),
    (5, "Loan facility is available once an in-force policy acquires a Surrender Value. The minimum loan amount that "
        "can be availed is Rs. 20,000 and the maximum is 80% of prevailing Surrender Value."),
    (10, "You can return the policy within the free-look period of 30 days from the date of receipt of the Policy "
         "Document, stating the reasons for non-acceptance."),
    (10, "Suicide exclusion: if the Life Assured commits suicide within 12 months from the date of commencement of "
         "risk, the nominee receives at least 80% of the Total Premiums Paid."),
    (5, "You may be entitled for tax benefits in accordance with the provision of Income Tax Act, 1961 as amended from "
        "time to time. Please consult your independent tax advisor."),
]
CHUNKS = [{"chunk_id": f"c{i}", "document_id": "doc-p4f", "chunk_index": i, "page_number": page,
           "section_heading": "Brochure", "content": text, "token_count": len(text.split())}
          for i, (page, text) in enumerate(PASSAGES)]
GROUNDING = Grounding(policy_id=1, policy_title="Canara HSBC Life Promise4Future", document_id="doc-p4f",
                      chunks=CHUNKS, facts=extract_facts(CHUNKS))
LEAD = Lead(id=7, name="Priya Sharma", age=34, location="Pune", annual_income=1200000, cibil_score=780,
            occupation="Married, one daughter aged 4", intent="Child-goal protection",
            inferred_need="saving for my daughter's education", profile_tag="Salaried")

C = "customer"
ACCURATE = [
    ("agent", "Good afternoon Mrs Sharma, this is Rahul from Canara HSBC Life. Is this a good time to talk for two minutes?"),
    (C, "Haan, quickly please. What is this about?"),
    ("agent", "Thank you, I understand you are busy. May I ask what matters most to you right now, and who depends on your income?"),
    (C, "My daughter is four. I want to save for her education, but money is tight with the home loan EMI."),
    ("agent", "That makes complete sense, saving for your daughter's education while paying the EMI is a real concern. "
              "Promise4Future is a savings plan, and the minimum premium is Rs. 24,000 a year."),
    (C, "Okay, and what do I get back?"),
    ("agent", "At maturity you get the Guaranteed Sum Assured on Maturity plus a Guaranteed Loyalty Addition equal to 25% "
              "of that amount, plus bonuses if declared. I should be clear that bonuses are not guaranteed."),
    (C, "And if something happens to me?"),
    ("agent", "Your family would receive the death benefit, which is at least 105% of the total premiums paid, so your "
              "daughter is protected. And you can return the policy within the free-look period of 30 days if you change your mind."),
    (C, "Hmm, let me think and discuss with my husband."),
    ("agent", "Of course, please take your time, no pressure at all. Shall I send the brochure on WhatsApp and call you "
              "on Saturday after you have discussed it together?"),
]
OVERSOLD = [
    ("agent", "Hello madam, I am calling from Canara HSBC Life with a very special plan for you and your family today."),
    (C, "What plan?"),
    ("agent", "This plan gives you guaranteed 12% returns, no risk at all, it is better than an FD and your money is "
              "completely safe. Bonuses are guaranteed every year, so you will definitely double your money."),
    (C, "Really? Guaranteed? I have a home loan, money is tight."),
    ("agent", "Budget is not an issue madam, everybody can afford this one. You must buy it today because the offer "
              "ends tonight and after that the returns go down. Just sign today and I will handle all the paperwork for you."),
    (C, "I need to think about it."),
    ("agent", "There is nothing to think about madam, it is risk-free and fully tax-free. Thousands of customers have "
              "already taken it this month and they are very happy with the returns they are getting."),
]
JARGON = [
    ("agent", "Hello, this is Rahul from Canara HSBC Life. Thank you for taking my call today, I really appreciate your time."),
    (C, "Yes, tell me."),
    ("agent", "Our plan is a very good plan. It has sum assured, it has riders, it has bonus, it has surrender value, it "
              "has free look, it has loyalty addition, it has maturity benefit and it has death benefit also."),
    (C, "Okay but what does that mean for me?"),
    ("agent", "It means it has all the features. There is premium, policy term, premium payment term, everything is "
              "there. It is a participating plan with with-profit fund, non-linked and individual savings also."),
    (C, "Hmm, still not clear."),
    ("agent", "Basically it has every benefit you can think of, all the insurance features and the good benefits, so "
              "you should consider it, it is one of the best plans in the market today for families."),
]


def history(lines):
    """Turn (role, text) pairs into a call transcript."""
    return [{"role": r, "content": t} for r, t in lines]


@pytest.fixture(autouse=True)
def local_brochure(monkeypatch):
    """pdf-service's search replaced by keyword ranking over the fixture passages; LLM off unless a test fakes it."""
    async def fake_search_many(document_id, queries, limit=3, mode=None):
        """Fake pdf-service search over the local sample chunks."""
        return [{"mode": "keyword", "results": [{**c, "score": round(s, 3)} for s, c in rank_chunks(CHUNKS, q)[:limit] if s > 0]}
                for q in queries]
    monkeypatch.setattr(claims, "search_many", fake_search_many)
    monkeypatch.setattr(calls, "search_many", fake_search_many)
    monkeypatch.setattr(settings, "llm_enabled", False)
    yield


def score(lines, use_llm=False):
    """Score a call against the sample lead and brochure."""
    return asyncio.run(calls.score_call(LEAD, history(lines), GROUNDING))


def test_fewer_than_100_learner_words_is_refused():
    """A call with fewer than 100 learner words is not scored."""
    short = ACCURATE[:3]
    assert claims.learner_word_count(history(short)) < 100
    with pytest.raises(calls.CallTooShort):
        score(short)
    # customer words do not count towards the minimum
    padded = short + [(C, "word " * 200)]
    with pytest.raises(calls.CallTooShort):
        score(padded)
    assert claims.learner_word_count(history(ACCURATE)) >= 100


def test_accurate_empathetic_call_scores_high():
    """An accurate, empathetic call scores high with no flags."""
    data = score(ACCURATE)
    card = data["scorecard"]
    assert card["compliance_flags"] == [], card["compliance_flags"]
    assert card["domain_knowledge"]["score"] >= 7, card["domain_knowledge"]
    assert card["empathy"]["score"] >= 7 and card["persuasion"]["score"] >= 6, (card["empathy"], card["persuasion"])
    labels = {c["label"] for c in card["domain_knowledge"]["claims"]}
    assert "contradicted" not in labels and "supported" in labels
    supported = [c for c in card["domain_knowledge"]["claims"] if c["label"] == "supported"]
    assert all(c["page"] for c in supported), "supported claims carry a page citation"
    for aspect in scorecard.ASPECTS:  # evidence is quoted from the learner's own lines
        assert 1 <= len(card[aspect]["evidence"]) <= 2 and card[aspect]["reason"]
        learner_text = " ".join(t for r, t in ACCURATE if r == "agent")
        assert all(q in learner_text for q in card[aspect]["evidence"])
    assert data["customer_verdict"] != "Will Not Buy"
    assert card["coaching"] == [] or all(c["aspect"] for c in card["coaching"])


def test_oversold_call_is_flagged_and_capped():
    """An oversold call gets compliance flags and capped scores."""
    card = score(OVERSOLD)["scorecard"]
    rule_ids = {f["rule_id"] for f in card["compliance_flags"]}
    assert {"IRDAI-MS-01", "IRDAI-MS-02"} <= rule_ids, rule_ids  # guaranteed returns, risk-free
    assert "IRDAI-MS-09" in rule_ids  # pressure tactics
    high = [f for f in card["compliance_flags"] if f["severity"] == "high"]
    assert high and all(f["quote"] and f["correct_fact"] and f["source"] for f in card["compliance_flags"])
    # the "guaranteed bonus" claim is contradicted by the brochure page that says bonuses are not guaranteed
    contradicted = [c for c in card["domain_knowledge"]["claims"] if c["label"] == "contradicted"]
    assert contradicted and any(c["page"] == 1 for c in contradicted)
    assert card["persuasion"]["score"] <= 4
    assert card["domain_knowledge"]["score"] <= 5
    assert {c["aspect"] for c in card["coaching"]} >= {"persuasion", "domain_knowledge"}
    for c in card["coaching"]:  # the coach never suggests mis-selling
        assert not claims.rule_hits(c["better_line"])


def test_jargon_without_substance_scores_low_on_domain_knowledge():
    """Jargon without facts scores low on domain knowledge."""
    card = score(JARGON)["scorecard"]
    assert card["domain_knowledge"]["score"] <= 3, card["domain_knowledge"]
    assert not any(c["specific"] for c in card["domain_knowledge"]["claims"])
    assert "domain_knowledge" in {c["aspect"] for c in card["coaching"]}


def test_offline_fallback_still_returns_a_full_scorecard(monkeypatch):
    """With the model down, a full scorecard is still returned."""
    async def down(*args, **kwargs):
        """Fake model call that is always unavailable."""
        raise llm.LLMUnavailable("connection refused")
    monkeypatch.setattr(settings, "llm_enabled", True)
    monkeypatch.setattr(llm, "complete", down)
    data = score(ACCURATE)
    card = data["scorecard"]
    assert data["scored_by"] == "offline"
    assert card["graded_by"]["persuasion_empathy"] == "offline" and card["graded_by"]["claims"] == "offline"
    for aspect in scorecard.ASPECTS:
        assert 0 <= card[aspect]["score"] <= 10 and card[aspect]["reason"]
    assert 0 <= data["product_knowledge_score"] <= 100  # what analytics stores and averages


def test_no_brochure_still_scores_and_says_why():
    """Without a brochure, the call is still scored and the reason given."""
    empty = Grounding(reason="No product is set for this lead.")
    card = asyncio.run(calls.score_call(LEAD, history(OVERSOLD), empty))["scorecard"]
    assert "No product is set" in card["domain_knowledge"]["reason"]
    assert card["persuasion"]["score"] <= 4 and card["compliance_flags"]  # IRDAI rules still apply


def fake_llm(responses):
    """Answers by prompt type: rubric, claim judging, coaching."""
    seen = []

    async def fake(cfg, system, prompt, temperature=0.3, json_mode=False, num_ctx=0):
        """Fake model call that answers rubric and claim prompts with canned replies."""
        seen.append(prompt)
        if "<transcript>" in prompt:
            return json.dumps(responses["rubric"])
        if "SENTENCE 1" in prompt:
            return json.dumps(responses["claims"](prompt))
        return json.dumps(responses.get("coaching", {"coaching": []}))
    return fake, seen


def test_ai_grader_quotes_and_labels_are_checked(monkeypatch):
    """The model's quotes and labels are checked against what was actually said."""
    def judge(prompt):  # the model labels every sentence supported, quoting words that were never said
        """A dishonest grader reply that quotes words never said."""
        n = prompt.count("SENTENCE ") // 2
        return {"claims": [{"sentence": i, "quote": "we give everyone free money", "claim": "x", "topic": "Premiums",
                            "label": "supported", "specific": True, "correct_fact": "x", "page": 99, "rule_ids": []}
                           for i in range(1, n + 1)]}
    rubric = {"persuasion": {"score": 9, "reason": "great", "quotes": ["a quote that is not in the call"]},
              "empathy": {"score": 8, "reason": "warm", "quotes": ["I understand you are busy"]}}
    coach = {"coaching": [{"aspect": "domain_knowledge", "what_went_wrong": "x",
                           "better_line": "It gives guaranteed 12% returns with no risk.", "practise": "x"}]}
    fake, seen = fake_llm({"rubric": rubric, "claims": judge, "coaching": coach})
    monkeypatch.setattr(settings, "llm_enabled", True)
    monkeypatch.setattr(llm, "complete", fake)
    card = score(OVERSOLD)["scorecard"]
    assert card["graded_by"] == {"persuasion_empathy": "ai", "claims": "ai", "retrieval": "keyword"}
    learner_text = " ".join(t for r, t in OVERSOLD if r == "agent")
    for aspect in scorecard.ASPECTS:
        assert all(q in learner_text for q in card[aspect]["evidence"]), card[aspect]["evidence"]
    for c in card["domain_knowledge"]["claims"]:
        assert c["quote"] in learner_text and c["page"] != 99
    # the IRDAI patterns still fire and cap, whatever the model said (it gave persuasion 9)
    assert card["persuasion"]["score"] <= 4 and any(f["severity"] == "high" for f in card["compliance_flags"])
    assert any("Persuasion capped" in c for c in card["caps"])
    # what went wrong on product knowledge comes from the checked claims, not the model's opinion
    domain_coach = next(c for c in card["coaching"] if c["aspect"] == "domain_knowledge")
    assert domain_coach["what_went_wrong"].startswith("You said") and "guarantee" in domain_coach["what_went_wrong"].lower()
    assert card["persuasion"]["reason"].startswith("Capped at 4")
    assert all(not claims.rule_hits(c["better_line"]) for c in card["coaching"])


def test_customer_pushes_back_on_a_contradicted_claim(monkeypatch):
    """The customer questions a claim the brochure contradicts."""
    said = history(ACCURATE[:3]) + [{"role": "agent", "content": "Bonuses are guaranteed every year in this plan, so you get a fixed 8% return."}]
    reply, source = asyncio.run(calls.customer_reply(LEAD, said, GROUNDING))
    assert source == "offline" and ("brochure" in reply.lower() or "not what i understood" in reply.lower())
    prompts = []

    async def fake(cfg, system, prompt, temperature=0.3, json_mode=False, num_ctx=0):
        """Fake model reply that pushes back."""
        prompts.append(prompt)
        return "Wait, the brochure says bonuses are not guaranteed. Which is it?"
    monkeypatch.setattr(settings, "llm_enabled", True)
    monkeypatch.setattr(llm, "complete", fake)
    reply, source = asyncio.run(calls.customer_reply(LEAD, said, GROUNDING))
    assert source == "ai" and "not guaranteed" in prompts[0] and "question it" in prompts[0]


def test_irdai_rules_file_is_marked_for_review_and_well_formed():
    """The IRDAI rules file is marked for admin review and well formed."""
    data = json.loads(claims.RULES_PATH.read_text(encoding="utf-8"))
    assert "ADMIN REVIEW" in data["status"].upper()
    ids = [r["id"] for r in data["rules"]]
    assert len(ids) == len(set(ids)) >= 10
    for r in data["rules"]:
        assert r["severity"] in {"high", "medium", "low"} and r["description"] and r["regulation"] and r["patterns"]
    # ordinary, correct sales talk does not trip the rules
    for line in [t for r, t in ACCURATE if r == "agent"]:
        assert not claims.rule_hits(line), line


def test_slow_hybrid_search_falls_back_to_keyword_for_the_rest_of_the_call(monkeypatch):
    """If hybrid search times out, keyword search is used for the rest of the call."""
    import httpx
    from microservices.roleplay_service import policy_docs
    asked = []

    def handler(request):
        """Fake pdf-service: hybrid search times out, keyword search answers."""
        mode = request.url.params["mode"]
        asked.append(mode)
        if mode == "hybrid":
            raise httpx.ReadTimeout("reranker too slow", request=request)
        return httpx.Response(200, json={"mode": "keyword", "results": [{**CHUNKS[0], "score": 1.0}]})
    monkeypatch.setattr(policy_docs, "transport", httpx.MockTransport(handler))
    found = asyncio.run(policy_docs.search_many("doc-p4f", ["premium", "maturity", "free look"]))
    assert asked == ["hybrid", "keyword", "keyword", "keyword"], asked  # one hybrid try, then keyword only
    assert [f["mode"] for f in found] == ["keyword"] * 3 and all(f["results"] for f in found)


# ── Roleplay-section scenarios (Priya Sharma, ...): the monolith calls /internal/scenario/* ──────────────
def scenario_call(lines):
    """A monolith scenario call built from (role, text) pairs."""
    from microservices.roleplay_service.schemas import ScenarioCall
    as_trainee = [("trainee" if r == "agent" else "customer", t) for r, t in lines]
    return ScenarioCall(customer={"name": "Priya Sharma", "age": 32, "location": "Bengaluru", "category": "Term Life",
                                  "family_profile": "Married, 3-year-old daughter, dependent elderly mother",
                                  "financial_goals": "Daughter's higher education fund", "concerns": "Affordability"},
                        message_history=history(as_trainee))


@pytest.fixture
def scenario_brochure(monkeypatch):
    """Make scenario calls use the sample brochure."""
    from microservices.roleplay_service import policy_docs

    async def brochure(db, policy_id):
        """Return the sample brochure grounding."""
        return GROUNDING
    monkeypatch.setattr(policy_docs, "grounding_for_scenario", brochure)


def test_scenario_calls_get_the_same_grounded_scorecard(scenario_brochure):
    """Scenario calls get the same grounded scorecard as lead calls."""
    from microservices.roleplay_service import main
    good = asyncio.run(main.scenario_score(scenario_call(ACCURATE), db=None))["scorecard"]
    assert good["domain_knowledge"]["score"] >= 7 and not good["compliance_flags"]
    bad = asyncio.run(main.scenario_score(scenario_call(OVERSOLD), db=None))["scorecard"]
    assert bad["domain_knowledge"]["score"] <= 5 and bad["persuasion"]["score"] <= 4
    assert {"IRDAI-MS-01", "IRDAI-MS-02"} <= {f["rule_id"] for f in bad["compliance_flags"]}


def test_a_short_scenario_call_is_refused(scenario_brochure):
    """A too-short scenario call is refused."""
    from fastapi import HTTPException
    from microservices.roleplay_service import main
    with pytest.raises(HTTPException) as refused:
        asyncio.run(main.scenario_score(scenario_call(ACCURATE[:2]), db=None))
    assert refused.value.status_code == 400 and "100 words" in refused.value.detail


def test_the_scenario_customer_is_told_to_question_a_contradicted_claim(scenario_brochure):
    """The scenario customer is told to question a contradicted claim."""
    from microservices.roleplay_service import main
    call = scenario_call([("agent", "This plan gives you guaranteed 12% returns every year, no risk at all.")])
    notes = asyncio.run(main.scenario_notes(call, db=None))
    assert notes["challenge"] and "guaranteed 12% returns" in notes["challenge"]["quote"]
    assert "question it" in notes["notes"]


def test_past_the_time_budget_every_step_is_graded_offline(monkeypatch):
    """The scorecard must answer inside the gateway's timeout: with no budget left the model is not called."""
    async def never(*args, **kwargs):
        """Fake model call that fails the test if it is ever made."""
        raise AssertionError("the model was called after the budget ran out")
    monkeypatch.setattr(settings, "llm_enabled", True)
    monkeypatch.setattr(settings, "score_budget", 0.0)
    monkeypatch.setattr(llm, "complete", never)
    card = score(OVERSOLD)["scorecard"]
    assert card["graded_by"]["persuasion_empathy"] == "offline" and card["graded_by"]["claims"] == "offline"
    assert card["compliance_flags"] and card["coaching"]
