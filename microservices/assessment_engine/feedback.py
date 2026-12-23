"""Soft-skill feedback on written (scenario) answers, as the monolith gave it.

With the LLM down the result is the plain score summary, exactly like the monolith's
ai_service.complete_json fallback."""
import json
from typing import Any, Dict, List, Optional, Tuple

from ..grounding import llm
from .config import settings

SYSTEM = "You are an empathetic, practical sales assessment coach for Indian life insurance training."


SKILLS = ("empathy_score", "persuasion_score", "language_score")
MIN_WORDS = 5  # fewer than this is not an answer that soft skills can be read from
NON_ANSWERS = {"idk", "i dont know", "i don't know", "na", "n/a", "no idea", "nothing", "none", "-", "."}


def is_written(question: dict) -> bool:
    """Scenario / written questions: everything that is not MCQ, True/False or fill-in-the-blank."""
    kind = str(question.get("question_type") or question.get("type") or "").replace(" ", "").replace("/", "").lower()
    return kind not in ("mcq", "truefalse", "tf", "boolean", "fillblank")


def is_real_answer(answer: str) -> bool:
    """True when a written answer is long enough and is not a filler like 'idk' or 'no idea'."""
    text = " ".join(str(answer or "").split())
    return text.lower().strip(" .!?") not in NON_ANSWERS and len(text.split()) >= MIN_WORDS


def _clamp(value: Any) -> Optional[float]:
    """Turn a model score into a number from 0 to 100, or None if it is not a number."""
    try:
        return max(0.0, min(100.0, float(value)))
    except (TypeError, ValueError):
        return None


async def written_answer_feedback(percent: float, policy_id: Optional[int], weak: List[str], strong: List[str],
                                  questions: List[dict], answers: Dict[str, str],
                                  summary: Dict[str, Any]) -> Tuple[Dict[str, Any], str, Optional[float], Optional[float]]:
    """Returns (feedback dict for the response, ai_feedback text to store, empathy score, persuasion score).

    Soft skills are read only from the learner's own scenario answers. A blank or token answer scores 0 for
    every skill and is never sent to the model (before, the question text alone was enough to get rated).
    Each skill is averaged over ALL scenario questions, so a skipped question pulls it down."""
    written = [(i, q) for i, q in enumerate(questions) if is_written(q)]
    if not written:
        summary["strong_topics"] = []
        return {}, "Automatic Evaluation: MCQ Only. Assessed product knowledge.", None, None

    answered = [(i, q, " ".join(str(answers.get(str(i), "") or "").split())) for i, q in written]
    answered = [(i, q, a) for i, q, a in answered if is_real_answer(a)]
    if not answered:
        n = len(written)
        blank = sum(1 for i, _ in written if not str(answers.get(str(i), "") or "").strip())
        plural = "s" if n != 1 else ""
        if blank == n:
            said = f"You left all {n} scenario question{plural} blank"
        elif blank:
            said = (f"You left {blank} of {n} scenario questions blank and answered the rest in under "
                    f"{MIN_WORDS} words")
        else:
            said = (f"Your {n} scenario answer{plural} {'were' if n != 1 else 'was'} under {MIN_WORDS} words each "
                    "(a figure on its own, for example)")
        summary.update(
            empathy_score=0, persuasion_score=0, language_score=0, strong_topics=[],
            summary=f"{said}, so there was nothing to read empathy, persuasion or language from and each scores 0. "
                    "A correct figure still earns part of the question's marks.",
            coaching_points="Answer each scenario question in full sentences: what you would say to the customer and why.",
            recommendations=["Complete all scenario questions thoroughly.", "Write full sentences explaining your thought process."])
        return summary, json.dumps(summary, indent=2), 0, 0

    text = "\n\n".join(f"Answer {n}. Q: {q.get('prompt', 'Question')}\nA: {a}" for n, (_, q, a) in enumerate(answered, 1))
    prompt = (
        f"The learner scored {percent}% on an assessment for policy {policy_id}. "
        f"Weak topics: {weak}. Strong topics: {strong}.\n\n"
        f"The learner's written answers to scenario questions:\n{text}\n\n"
        "Score ONLY what the learner wrote, never the question. If an answer is vague, off-topic or lacks effort, "
        "score it very low (0-20).\n"
        "Provide a JSON object with empathy_score (0-100), persuasion_score (0-100), language_score (0-100), "
        "weak_topics (list), strong_topics (list), coaching_points (string), next_steps (list of strings), "
        "summary (2 sentence string), and recommended_revision_videos (list of objects with keys 'title' and 'chapter')."
        "\n\nReturn valid JSON only."
    )
    try:
        parsed = llm.parse_json(await llm.complete(settings, SYSTEM, prompt))
    except llm.LLMUnavailable:
        parsed = None
    if not isinstance(parsed, dict):  # the model is offline or answered badly: no soft-skill scores rather than guesses
        return summary, json.dumps(summary, indent=2), None, None
    feedback = parsed
    # The model rated the answered questions; blank ones are 0, so scale by the share answered
    share = len(answered) / len(written)
    for key in SKILLS:
        score = _clamp(feedback.get(key))
        feedback[key] = None if score is None else round(score * share, 1)
        summary[key] = feedback[key]
    skipped = len(written) - len(answered)
    if skipped:
        note = (f" {skipped} of {len(written)} scenario questions {'were' if skipped != 1 else 'was'} left blank or under {MIN_WORDS} words "
                "and scored 0, which lowers these skill scores.")
        feedback["summary"] = str(feedback.get("summary") or "").strip() + note
    for key in ("summary", "coaching_points", "recommendations", "weak_topics", "strong_topics"):
        if key in feedback:
            summary[key] = feedback[key]
    return feedback, json.dumps(feedback, indent=2), feedback.get("empathy_score"), feedback.get("persuasion_score")
