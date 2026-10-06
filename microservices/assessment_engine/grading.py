"""Papers and grading, ported unchanged from backend/services.py.

They must stay identical: the monolith's reports rebuild each learner's paper (seeded
shuffle of dynamic tests) and re-grade answers with its own copy of these functions."""
import json
import random
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# What a learner must not see while sitting the test
ANSWER_FIELDS = ("answer", "correct_answer", "rubric", "ideal_answer", "explanation", "correct_index", "citation_text")


def is_mcq(question: dict) -> bool:
    return question.get("question_type") == "MCQ" or question.get("type") == "MCQ"


def paper_for_user(questions_json: str, assessment_id: int, user_id: int) -> List[dict]:
    """The exact question list a learner sees. Dynamic tests draw a per-learner
    subset from the pool with a seeded RNG, so it can be rebuilt for reports."""
    try:
        data = json.loads(questions_json or "[]")
    except Exception:
        return []
    if not (isinstance(data, dict) and data.get("is_dynamic")):
        return data if isinstance(data, list) else []
    pool = data.get("pool", [])
    mcqs = [q for q in pool if is_mcq(q)]
    scenarios = [q for q in pool if not is_mcq(q)]
    rng = random.Random(f"{assessment_id}_{user_id}")
    rng.shuffle(mcqs)
    rng.shuffle(scenarios)
    subset = mcqs[:data.get("mcq_count", 10)] + scenarios[:data.get("scenario_count", 4)]
    rng.shuffle(subset)
    return subset


def score_answers(questions: List[dict], answers: Dict[str, str]) -> Tuple[float, List[str]]:
    total = 0.0
    earned_by_topic: Dict[str, List[float]] = {}
    for index, question in enumerate(questions):
        answer = (answers.get(str(index)) or "").strip().lower()
        topic = question.get("topic") or question.get("prompt", "Conceptual clarity")[:60]
        if is_mcq(question):
            earned = 1.0 if answer == str(question.get("answer", "")).lower().strip() else 0.0
        elif not answer:
            earned = 0.0
        else:
            rubric = [str(item).lower() for item in question.get("rubric", [])]
            earned = min(1.0, sum(1 for word in rubric if word in answer) / max(3, len(rubric)))
        total += earned
        earned_by_topic.setdefault(topic, []).append(earned)
    weak_topics = [topic for topic, scores in earned_by_topic.items() if sum(scores) / len(scores) < 0.6]
    return round((total / max(1, len(questions))) * 100, 2), weak_topics


def is_answer_wrong(question: dict, answer: str) -> bool:
    answer = str(answer or "").strip()
    if is_mcq(question):
        return answer.lower() != str(question.get("answer", "")).strip().lower()
    rubric = [str(item).lower() for item in question.get("rubric", []) if item]
    if not rubric:
        return False
    matched = sum(1 for token in rubric if token in answer.lower())
    return (matched / max(3, len(rubric))) < 0.6


def normalize_question(question: dict, index: int, assessment: Any, for_learner: bool) -> dict:
    """The monolith's question shape; learners get it without answers or rubric."""
    normalized = {
        "id": f"{assessment.id}-{index}",
        "question_index": index,
        "question_type": question.get("question_type") or question.get("type") or "Unknown",
        "marks": question.get("marks") or (1 if question.get("type") == "MCQ" else 2),
        "review_status": question.get("review_status") or "Needs Review",
        **question,
    }
    normalized["assessment_id"] = assessment.id
    normalized["assessment_title"] = assessment.title
    normalized["assessment_channel"] = assessment.channel
    if for_learner:
        for key in ANSWER_FIELDS:
            normalized.pop(key, None)
    return normalized


def json_id_list(raw: Optional[str]) -> List[int]:
    try:
        value = json.loads(raw or "[]")
        return [int(v) for v in value] if isinstance(value, list) else []
    except Exception:
        return []


def is_for_user(assessment: Any, user_id: int, user_channel: Optional[str]) -> bool:
    """Same rule as the frontend's isAssessmentForUser: assigned by id, targets 'All', or the learner's channel.
    'Global' tests are for their assigned learners only."""
    if user_id in json_id_list(assessment.assigned_to_users):
        return True
    channel = assessment.channel or "HSBC"
    return channel == "All" or channel == (user_channel or "HSBC")


# The database stores naive UTC datetimes; the API marks them with "Z"
def to_utc_naive(value: Optional[datetime]) -> Optional[datetime]:
    if value is None or value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def utc_iso(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat().replace("+00:00", "Z")


def row_dict(row: Any) -> dict:
    data = {c.name: getattr(row, c.name) for c in row.__table__.columns}
    return {k: utc_iso(v) if isinstance(v, datetime) else v for k, v in data.items()}


def breakdown(questions_json: str, assessment_id: int, user_id: int, answers: Dict[str, str]) -> List[dict]:
    """Each question of a learner's paper with what they answered and whether it was right.
    The one place attempts are re-graded for reports (analytics-service reads it from /export/attempts)."""
    rows = []
    for idx, q in enumerate(paper_for_user(questions_json, assessment_id, user_id)):
        given = str(answers.get(str(idx), "") or "").strip()
        rows.append({
            "index": idx,
            "prompt": q.get("prompt", ""),
            "type": "MCQ" if is_mcq(q) else (q.get("question_type") or q.get("type") or "Scenario"),
            "topic": q.get("topic") or "General",
            "answer_given": given,
            "correct_answer": q.get("answer") or q.get("ideal_answer") or "",
            "explanation": q.get("explanation", ""),
            "correct": bool(given) and not is_answer_wrong(q, given),
        })
    return rows
