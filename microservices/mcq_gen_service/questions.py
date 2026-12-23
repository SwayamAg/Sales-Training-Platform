"""Question rules shared by manual entry, edits, AI output and the legacy import."""
import hashlib
import re
from typing import Any, Dict, List

DEFAULT_MARKS = {"MCQ": 1, "TrueFalse": 1, "Scenario": 2, "Short Answer": 2}


def _clean(text: Any) -> str:
    """Collapse whitespace and trim the text."""
    return re.sub(r"\s+", " ", str(text or "")).strip()


def clean_list(value: Any) -> List[str]:
    """Turn a list, or text split by newlines or semicolons, into a list of distinct non-empty strings."""
    if isinstance(value, str):
        value = re.split(r"\n|;", value)
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for item in value:
        text = _clean(item).strip(" -•\t")
        if text and text.lower() not in (o.lower() for o in out):
            out.append(text)
    return out


def normalize_question(data: Dict[str, Any]) -> Dict[str, Any]:
    """Validate the type-specific fields and fill the derived ones.

    Raises ValueError with a message fit to show an admin."""
    q = dict(data)
    qtype = q["question_type"]
    q["prompt"] = _clean(q.get("prompt"))
    if len(q["prompt"]) < 5:
        raise ValueError("The question text is empty")
    answer = _clean(q.get("answer"))

    if qtype == "MCQ":
        options = clean_list(q.get("options"))
        if len(options) < 2:
            raise ValueError("An MCQ needs at least two options")
        lowered = [o.lower() for o in options]
        if answer.lower() in lowered:
            index = lowered.index(answer.lower())
        elif len(answer) == 1 and answer.upper() in "ABCDEF" and "ABCDEF".index(answer.upper()) < len(options):
            index = "ABCDEF".index(answer.upper())  # models sometimes answer with the option letter
        else:
            raise ValueError("The correct answer must match one of the options")
        q.update(options=options, answer=options[index], correct_index=index, rubric=[], ideal_answer=None)
    elif qtype == "TrueFalse":
        answer = answer.capitalize()
        if answer not in ("True", "False"):
            raise ValueError("A True/False answer must be 'True' or 'False'")
        q.update(options=["True", "False"], answer=answer, correct_index=0 if answer == "True" else 1,
                 rubric=[], ideal_answer=None)
    else:  # Scenario / Short Answer: graded against the rubric
        ideal = _clean(q.get("ideal_answer")) or answer
        rubric = clean_list(q.get("rubric"))[:8]
        if not (ideal or rubric):
            raise ValueError("A scenario question needs an ideal answer or rubric keywords")
        q.update(options=[], answer=ideal, ideal_answer=ideal, rubric=rubric, correct_index=None)

    q["marks"] = int(q.get("marks") or DEFAULT_MARKS[qtype])
    q["topic"] = _clean(q.get("topic")) or "General"
    return q


def fingerprint(prompt: str, answer: str) -> str:
    """Stable identity of a question's content, used to skip regenerated duplicates."""
    norm = re.sub(r"[^a-z0-9]+", " ", f"{prompt} || {answer}".lower()).strip()
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:20]


def is_placeholder(q: Dict[str, Any]) -> bool:
    """The monolith's failed-AI filler questions ("Option A is correct...")."""
    options = " ".join(str(o) for o in q.get("options") or [])
    prompt = str(q.get("prompt") or "")
    return "Option A is correct" in options or prompt.startswith("Which of the following best describes the objective")


def to_legacy(q: Dict[str, Any]) -> Dict[str, Any]:
    """Shape a question like the monolith's question-bank JSON so the existing frontend can use it."""
    true_false = q["question_type"] == "TrueFalse"
    legacy = {
        "qid": q.get("legacy_qid") or q["id"],
        "id": q["id"],
        "type": "MCQ" if true_false else q["question_type"],
        "question_type": "MCQ" if true_false else q["question_type"],
        "prompt": q["prompt"],
        "answer": q["answer"],
        "explanation": q.get("explanation") or "",
        "marks": q["marks"],
        "difficulty": q["difficulty"],
        "topic": q["topic"],
        "channel": q["channel"],
        "policy_id": q.get("policy_id"),
        "policy_title": q.get("policy_title") or "General",
        "review_status": q["status"],
        "source": q["source"],
        "page_number": q.get("page_number"),
        "citation_text": q.get("citation_text"),
    }
    if q["question_type"] in ("MCQ", "TrueFalse"):
        legacy["options"] = q["options"]
    else:
        legacy["ideal_answer"] = q.get("ideal_answer") or q["answer"]
        legacy["rubric"] = q.get("rubric") or []
    if true_false:
        legacy["format"] = "TrueFalse"
    return legacy
