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


def is_fill_blank(question: dict) -> bool:
    return _type(question) == "fillblank"


def is_objective(question: dict) -> bool:
    """One right answer, marked right or wrong: MCQ, True/False and fill-in-the-blank."""
    return is_mcq(question) or is_fill_blank(question)


def fill_blank_correct(expected: str, given: str) -> bool:
    """The missing figure or term, written any reasonable way: "25%" = "25 %" = "25 percent",
    "Rs. 20,000" = "20000", "12 months" = "12 month"; a different number is wrong."""
    def norm(text: str) -> List[str]:
        return _words(re.sub(r"(?<=\d),(?=\d)", "", str(text or "")))
    e, g = norm(expected), norm(given)
    if not g:
        return False
    numbers = lambda ws: [w for w in ws if any(ch.isdigit() for ch in w)]
    if numbers(e):
        if numbers(g) != numbers(e):
            return False
        units_given = {w.rstrip("s") for w in g}
        return all(w.rstrip("s") in units_given for w in e if not w.isdigit() and w not in ("rs", "inr", "percent"))
    return e == g


def objective_correct(question: dict, given: str) -> bool:
    if is_fill_blank(question):
        return fill_blank_correct(question.get("answer", ""), given)
    return bool(given) and str(given).strip().lower() == str(question.get("answer", "")).strip().lower()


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
    mcqs = [q for q in pool if is_objective(q)]  # fill-in-the-blank counts with the objective questions
    scenarios = [q for q in pool if not is_objective(q)]
    rng = random.Random(f"{assessment_id}_{user_id}")
    rng.shuffle(mcqs)
    rng.shuffle(scenarios)
    subset = mcqs[:data.get("mcq_count", 10)] + scenarios[:data.get("scenario_count", 4)]
    rng.shuffle(subset)
    return subset


def marks_of(question: dict) -> float:
    """A question's marks, with the same defaults the paper shows (MCQ and True/False 1, written 2)."""
    try:
        return float(question.get("marks")) or (1.0 if is_objective(question) else 2.0)
    except (TypeError, ValueError):
        return 1.0 if is_objective(question) else 2.0


def score_answers(questions: List[dict], answers: Dict[str, str]) -> Tuple[float, List[str]]:
    """Percent of the paper's MARKS earned (a 2-mark scenario counts twice an MCQ), and the weak topics."""
    total = 0.0
    earned_by_topic: Dict[str, List[float]] = {}
    for index, question in enumerate(questions):
        answer = (answers.get(str(index)) or "").strip().lower()
        topic = question.get("topic") or question.get("prompt", "Conceptual clarity")[:60]
        if is_objective(question):
            earned = 1.0 if objective_correct(question, answer) else 0.0
        elif not answer:
            earned = 0.0
        else:
            earned, _ = written_score(question, answer)
        total += earned * marks_of(question)
        earned_by_topic.setdefault(topic, []).append(earned)
    weak_topics = [topic for topic, scores in earned_by_topic.items() if sum(scores) / len(scores) < 0.6]
    return round((total / max(1.0, sum(marks_of(q) for q in questions))) * 100, 2), weak_topics


def is_answer_wrong(question: dict, answer: str) -> bool:
    """True when an answer is wrong: a wrong MCQ choice, or a written answer below the pass share.

    Written questions without a rubric are never counted wrong.
    """
    answer = str(answer or "").strip()
    if is_objective(question):
        return not objective_correct(question, answer)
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
    """Whole-word match from the start of a word ("cover" in "coverage", not "need" in "kneed").
    A phrase matches when each of its content words is in the answer, in any order ("prevailing
    surrender value" in "80% of the surrender value prevailing then")."""
    parts = [w for w in _words(term) if w not in FUNCTION_WORDS] or _words(term)
    return bool(parts) and all(re.search(r"\b" + re.escape(w), answer) for w in parts)


FIGURE_IN_TERM = re.compile(r"(?:rs\.?\s?|₹\s?)?\d[\d,]*(?:\.\d+)?\s?(?:%|days?|months?|years?|times|lakhs?|crores?)?", re.I)
ITEM_SPLIT = re.compile(r";|,(?!\d{2})")  # "a, b" splits; "Rs. 20,000" does not


def rubric_parts(rubric: List[Any]) -> Tuple[List[str], List[str]]:
    """(figures, key terms) from a rubric. Models often return one long item ("80% of Total Premiums
    Paid, suicide within 12 months, surrender value"): it is split at commas, each figure becomes a
    figure on its own ("80%", "12 months") and the words left over a key term ("total premiums paid")."""
    figures: List[str] = []
    terms: List[str] = []
    for item in rubric:
        for piece in ITEM_SPLIT.split(str(item or "").lower()):
            piece = " ".join(piece.split())
            if not piece:
                continue
            found = [m.group(0).strip() for m in FIGURE_IN_TERM.finditer(piece) if any(c.isdigit() for c in m.group(0))]
            figures += found
            rest = FIGURE_IN_TERM.sub(" ", piece) if found else piece
            words = [w for w in _words(rest) if w not in FUNCTION_WORDS]
            if words:
                terms.append(" ".join(words))
    return list(dict.fromkeys(figures)), list(dict.fromkeys(terms))


FACT_SHARE = 0.4  # (below PASS_SHARE: a bare figure is partly right, not right) of a written question's marks, for stating the brochure's figure correctly


def _has_figure(term: str, answer: str) -> bool:
    """Like _has_term, but "25%" must not match "250" or "2.5": the figure ends where the term does."""
    parts = _words(term)
    return bool(parts) and re.search(r"(?<![\d.])" + r"\W+".join(map(re.escape, parts)) + r"(?![\d.]\d)(?!\d)",
                                     answer) is not None


def written_score(question: dict, answer: str) -> Tuple[float, str]:
    """(share of the question's marks earned, 0..1; a note on how it was judged).

    Rubric items with a digit in them ("25%", "12 months") are the brochure's figures. When a question
    has them, stating them all earns FACT_SHARE of the marks on its own, even as a bare figure; the rest
    is for explaining it in sentences, judged as below on the other rubric words."""
    answer = str(answer or "").strip().lower()
    facts, rest = rubric_parts(question.get("rubric", []))
    if not answer or not facts:
        return _explanation_score(dict(question, rubric=rest), answer)
    found = sum(1 for t in facts if _has_figure(t, answer))
    fact_part = FACT_SHARE * found / len(facts)
    fact_note = (f"figure correct ({', '.join(facts)})" if found == len(facts)
                 else f"figure missing or wrong (the brochure says {', '.join(facts)})")
    if rest:
        # With the figure checked separately, two of the key points make a full explanation: model-written
        # rubrics pad the list ("contingent need") with words a correct answer has no reason to use
        explained, note = _explanation_score(dict(question, rubric=rest), answer, min_terms=min(2, len(rest)),
                                             enough=min(2, len(rest)))
    else:  # only figures to look for: any real sentence is the explanation
        explained = 1.0 if len(_words(answer)) >= 4 else 0.0
        note = "in sentences" if explained else "too short"
    if explained == 0 and _words(answer) and len(_words(answer)) < 4:
        note = "no explanation, only the figure"
    if found < len(facts):  # a fluent answer with the wrong figure would mislead the customer: never a pass
        explained /= 2
    return round(fact_part + (1 - FACT_SHARE) * explained, 4), f"{fact_note}; explanation: {note}"


def _term_credit(term: str, answer: str) -> float:
    """1 for the whole key point; for a phrase, the share of its content words present ("loan facility"
    in an answer that says "loan" but not "facility": 0.5)."""
    if _has_term(term, answer):
        return 1.0
    parts = [w for w in _words(term) if w not in FUNCTION_WORDS]
    if len(parts) < 2:
        return 0.0
    return sum(1 for w in parts if re.search(r"\b" + re.escape(w), answer)) / len(parts)


def _explanation_score(question: dict, answer: str, min_terms: int = 3, enough: Optional[int] = None) -> Tuple[float, str]:
    answer = str(answer or "").strip().lower()
    rubric = [str(item).lower() for item in question.get("rubric", []) if str(item).strip()]
    if not answer:
        return 0.0, "no answer"
    if not rubric:
        return 0.0, "no rubric to grade against"
    credits = [_term_credit(term, answer) for term in dict.fromkeys(rubric)]
    matched = sum(1 for c in credits if c == 1.0)
    needed = enough if enough else max(min_terms, len(rubric))
    coverage = min(1.0, sum(credits) / max(1, needed))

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
        "marks": question.get("marks") or (1 if is_objective(question) else 2),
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
            "type": "MCQ" if is_mcq(q) else ("FillBlank" if is_fill_blank(q) else (q.get("question_type") or q.get("type") or "Scenario")),
            "topic": q.get("topic") or "General",
            "answer_given": given,
            "correct_answer": q.get("answer") or q.get("ideal_answer") or "",
            "explanation": q.get("explanation", ""),
            "correct": bool(given) and not is_answer_wrong(q, given),
            # share of the marks earned (0..1): exact match for MCQ and True/False, rubric coverage for written answers
            "earned": (1.0 if objective_correct(q, given) else 0.0)
                      if is_objective(q) or _type(q) == "truefalse" else (written_score(q, given)[0] if given else 0.0),
            **({} if is_objective(q) else {"grading_note": written_score(q, given)[1]}),
        })
    return rows
