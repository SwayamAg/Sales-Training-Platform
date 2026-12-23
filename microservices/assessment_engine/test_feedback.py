"""Soft-skill scores on scenario answers (feedback.py): blank or token answers score 0 and are never sent
to the model; skipped questions pull the skills down.

    python -m pytest microservices/assessment_engine/test_feedback.py
"""
import asyncio
import json

from microservices.assessment_engine import feedback as F

QUESTIONS = [{"question_type": "MCQ", "prompt": "Grace period?", "answer": "30 days"},
             {"question_type": "True/False", "prompt": "Loyalty addition is 8% of the sum assured on maturity.", "answer": "True"},
             {"question_type": "Scenario", "prompt": "A customer asks about the survival benefit. Explain what applies."},
             {"question_type": "Scenario", "prompt": "A customer asks about the policy loan interest rate. Explain."}]
GOOD = "I understand you want certainty for your family, so here is exactly what the brochure guarantees on maturity."


def grade(answers, model_reply=None, monkeypatch=None):
    """Run written-answer feedback with a fake model reply; return the feedback, scores and prompts sent."""
    sent = []

    async def complete(settings, system, prompt):
        """Fake model call: record the prompt and return the canned reply."""
        sent.append(prompt)
        return json.dumps(model_reply)
    monkeypatch.setattr(F.llm, "complete", complete)
    summary = {"empathy_score": None, "persuasion_score": None, "language_score": None}
    fb, _, empathy, persuasion = asyncio.run(F.written_answer_feedback(50, 1, [], [], QUESTIONS, answers, summary))
    return fb, empathy, persuasion, sent


def test_blank_scenario_answers_score_zero_and_never_reach_the_model(monkeypatch):
    # the MCQ and True/False answers are not written answers; the question text alone must not be rated
    """Blank scenario answers score 0 and are not sent to the model."""
    fb, empathy, persuasion, sent = grade({"0": "30 days", "1": "True"}, {"empathy_score": 70}, monkeypatch)
    assert (empathy, persuasion, fb["language_score"]) == (0, 0, 0) and not sent


def test_token_answers_count_as_blank(monkeypatch):
    """One-word filler answers count as blank."""
    fb, empathy, _, sent = grade({"2": "idk", "3": "loan"}, {"empathy_score": 70}, monkeypatch)
    assert empathy == 0 and not sent


def test_a_skipped_question_pulls_the_skills_down(monkeypatch):
    """A skipped scenario question lowers the soft-skill scores, and only answered ones are sent."""
    reply = {"empathy_score": 80, "persuasion_score": 70, "language_score": 90, "summary": "Good."}
    fb, empathy, persuasion, sent = grade({"2": GOOD}, reply, monkeypatch)
    assert (empathy, persuasion, fb["language_score"]) == (40.0, 35.0, 45.0)
    assert "1 of 2 scenario questions was left blank" in fb["summary"]
    assert len(sent) == 1 and "loan interest" not in sent[0]  # only the answered question is sent
    full, empathy, _, _ = grade({"2": GOOD, "3": GOOD}, reply, monkeypatch)
    assert empathy == 80.0


def test_model_scores_are_clamped_and_junk_is_dropped(monkeypatch):
    """Model scores are kept between 0 and 100, and non-numbers are dropped."""
    fb, empathy, persuasion, _ = grade({"2": GOOD, "3": GOOD},
                                       {"empathy_score": 400, "persuasion_score": "x", "language_score": -5}, monkeypatch)
    assert (empathy, persuasion, fb["language_score"]) == (100.0, None, 0.0)


def test_an_unusable_model_reply_gives_no_soft_skill_scores_rather_than_guesses(monkeypatch):
    """A reply that is not JSON gives no soft-skill scores at all."""
    async def complete(*a, **k):
        """Fake model call that returns text, not JSON."""
        return "not json"
    monkeypatch.setattr(F.llm, "complete", complete)
    summary = {"empathy_score": None, "persuasion_score": None, "language_score": None}
    _, _, empathy, persuasion = asyncio.run(F.written_answer_feedback(50, 1, [], [], QUESTIONS, {"2": GOOD}, summary))
    assert empathy is None and persuasion is None


def test_a_test_without_scenario_questions_has_no_soft_skill_scores(monkeypatch):
    """A test with only MCQs has no soft-skill scores."""
    summary = {}
    _, stored, empathy, _ = asyncio.run(F.written_answer_feedback(100, 1, [], [], QUESTIONS[:2], {"0": "30 days"}, summary))
    assert empathy is None and "MCQ Only" in stored
