"""Papers and grading. Papers (and the seeded per-learner subset of dynamic tests) are as the
monolith built them; this is now the only copy, and analytics-service reads its results from
/export/attempts.

Written (scenario / short-answer) answers used to score on rubric words appearing anywhere,
as substrings, so a bare keyword list or the question pasted back scored full marks (§3.2).
written_score() credits whole-word matches only, and discounts answers that are a keyword list,
a restatement of the question, or a fragment."""
import json
import random
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# What a learner must not see while sitting the test
ANSWER_FIELDS = ("answer", "correct_answer", "rubric", "ideal_answer", "explanation", "correct_index", "citation_text")


def _type(question: dict) -> str:
    """A question's type in lower case without spaces or slashes ('mcq', 'truefalse', 'scenario', ...)."""
    return str(question.get("question_type") or question.get("type") or "").replace(" ", "").replace("/", "").lower()


def is_mcq(question: dict) -> bool:
    """True for multiple-choice questions."""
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
    """Grade a paper: return the percentage scored and the topics the learner was weak on.

    MCQs score 1 or 0; written answers are scored against their rubric.
    """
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
            earned, _ = written_score(question, answer)
        total += earned
        earned_by_topic.setdefault(topic, []).append(earned)
    weak_topics = [topic for topic, scores in earned_by_topic.items() if sum(scores) / len(scores) < 0.6]
    return round((total / max(1, len(questions))) * 100, 2), weak_topics


def is_answer_wrong(question: dict, answer: str) -> bool:
    """True when an answer is wrong: a wrong MCQ choice, or a written answer below the pass share.

    Written questions without a rubric are never counted wrong.
    """
    answer = str(answer or "").strip()
    if is_mcq(question):
        return answer.lower() != str(question.get("answer", "")).strip().lower()
    if not [item for item in question.get("rubric", []) if item]:
        return False
    return written_score(question, answer)[0] < PASS_SHARE


# ── Written answers ──────────────────────────────────────────────────────────
PASS_SHARE = 0.6  # a written answer earning less than this share counts as wrong (and its topic as weak)
FUNCTION_WORDS = set("""a an the and or but so if then than that this these those it its is are was were be been being
to of in on at for with by from as about into over under after before during until while because
i you he she we they me him her us them my your his our their who what which when where why how
do does did can could will would shall should may might must not no yes also only just very more most
any all each every some such there here have has had get gets got
hai hain ka ki ke ko se aur toh bhi mein par ya jo""".split())
WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")


def _words(text: str) -> List[str]:
    """The lower-case words of a text."""
    return WORD.findall(str(text or "").lower())


def _has_term(term: str, answer: str) -> bool:
    """Whole-word match from the start of a word ("cover" in "coverage", not "need" in "kneed");
    a phrase matches with any spacing."""
    parts = _words(term)
    return bool(parts) and re.search(r"\b" + r"\W+".join(map(re.escape, parts)), answer) is not None


def written_score(question: dict, answer: str) -> Tuple[float, str]:
    """(share of the question's marks earned, 0..1; a note on how it was judged)."""
    answer = str(answer or "").strip().lower()
    rubric = [str(item).lower() for item in question.get("rubric", []) if str(item).strip()]
    if not answer:
        return 0.0, "no answer"
    if not rubric:
        return 0.0, "no rubric to grade against"
    matched = sum(1 for term in dict.fromkeys(rubric) if _has_term(term, answer))
    coverage = min(1.0, matched / max(3, len(rubric)))

    words = _words(answer)
    content = [w for w in words if w not in FUNCTION_WORDS]
    items = [i for i in re.split(r"[,;|/\n]+", answer) if i.strip()]
    prompt_words = set(_words(question.get("prompt", "")))
    own_words = {w for w in content if w not in prompt_words}
    factor, note = 1.0, f"{matched} of {len(rubric)} key points"
    if len(words) < 4:
        factor, note = 0.5, note + "; too short to be an explanation"
    elif len(items) >= 3 and sorted(len(_words(i)) for i in items)[len(items) // 2] <= 2:
        factor, note = 0.3, note + "; a list of keywords, not an explanation"
    elif sum(1 for w in words if w in FUNCTION_WORDS) / len(words) < 0.15:
        factor, note = 0.3, note + "; keywords without sentences"
    elif len(own_words) < 3 and len(content) >= 3:
        factor, note = 0.3, note + "; restates the question instead of answering it"
    return round(coverage * factor, 4), note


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
    """Parse a JSON list of ids, returning [] for anything that is not one."""
    try:
        value = json.loads(raw or "[]")
        return [int(v) for v in value] if isinstance(value, list) else []
    except Exception:
        return []


def is_for_user(assessment: Any, user_id: int, user_channel: Optional[str]) -> bool:
    """Same rule as the frontend's isAssessmentForUser: assigned by id, targets 'All', or the learner's channel.
    'Global' tests are for their assigned learners only."""
    if user_id in json_id_list(assessment.user_ids):
        return True
    channel = assessment.channel or "HSBC"
    return channel == "All" or channel == (user_channel or "HSBC")


# The database stores naive UTC datetimes; the API marks them with "Z"
def to_utc_naive(value: Optional[datetime]) -> Optional[datetime]:
    """Convert a timezone-aware datetime to naive UTC; naive values pass through."""
    if value is None or value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def utc_iso(value: Optional[datetime]) -> Optional[str]:
    """Format a datetime as an ISO string in UTC ending in Z (naive datetimes are taken as UTC)."""
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat().replace("+00:00", "Z")


def row_dict(row: Any) -> dict:
    """Turn a database row into a dict for JSON, with datetimes as UTC ISO strings."""
    data = {c.name: getattr(row, c.name) for c in row.__table__.columns}
    if row.__tablename__ == "assessments":
        data["assigned_to_users"] = data["user_ids"]  # old name, kept for older clients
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
            # share of the marks earned (0..1): exact match for MCQ and True/False, rubric coverage for written answers
            "earned": (1.0 if given.lower() == str(q.get("answer", "")).strip().lower() else 0.0)
                      if is_mcq(q) or _type(q) == "truefalse" else (written_score(q, given)[0] if given else 0.0),
            **({} if is_mcq(q) else {"grading_note": written_score(q, given)[1]}),
        })
    return rows
