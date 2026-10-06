"""Soft-skill feedback on written (scenario) answers, as the monolith gave it.

With the LLM down the result is the plain score summary, exactly like the monolith's
ai_service.complete_json fallback."""
import json
from typing import Any, Dict, List, Optional, Tuple

from ..grounding import llm
from .config import settings

SYSTEM = "You are an empathetic, practical sales assessment coach for Indian life insurance training."


async def written_answer_feedback(percent: float, policy_id: Optional[int], weak: List[str], strong: List[str],
                                  questions: List[dict], answers: Dict[str, str],
                                  summary: Dict[str, Any]) -> Tuple[Dict[str, Any], str, Optional[float], Optional[float]]:
    """Returns (feedback dict for the response, ai_feedback text to store, empathy score, persuasion score)."""
    text_answers = [f"Q: {q.get('prompt', 'Question')}\nA: {answers.get(str(i), '')}"
                    for i, q in enumerate(questions) if q.get("question_type") != "MCQ" and q.get("type") != "MCQ"]
    text = "\n\n".join(text_answers)

    if len(text.strip()) > 15:
        prompt = (
            f"The learner scored {percent}% on an assessment for policy {policy_id}. "
            f"Weak topics: {weak}. Strong topics: {strong}.\n\n"
            f"Text-based answers provided by the learner:\n{text}\n\n"
            "Based STRICTLY on these text-based answers, evaluate the soft skills. If the answers are very short, say 'idk', "
            "or lack effort, score them very low (0-20).\n"
            "Provide a JSON object with empathy_score (0-100), persuasion_score (0-100), language_score (0-100), "
            "weak_topics (list), strong_topics (list), coaching_points (string), next_steps (list of strings), "
            "summary (2 sentence string), and recommended_revision_videos (list of objects with keys 'title' and 'chapter')."
            "\n\nReturn valid JSON only."
        )
        try:
            parsed = llm.parse_json(await llm.complete(settings, SYSTEM, prompt))
        except llm.LLMUnavailable:
            parsed = None
        feedback = parsed if isinstance(parsed, dict) else summary
        for key in ("summary", "coaching_points", "recommendations", "weak_topics", "strong_topics"):
            if key in feedback:
                summary[key] = feedback[key]
        return feedback, json.dumps(feedback, indent=2), feedback.get("empathy_score"), feedback.get("persuasion_score")

    if text_answers:
        summary.update(
            empathy_score=0, persuasion_score=0, language_score=0, strong_topics=[],
            summary="Your responses were empty or too short. AI grading requires detailed answers.",
            coaching_points="You must provide comprehensive answers to the scenario questions to receive soft-skill feedback.",
            recommendations=["Complete all scenario questions thoroughly.", "Write full sentences explaining your thought process."])
        return {}, "Your responses were empty or too short. AI grading requires detailed answers to assess soft skills.", 0, 0

    summary["strong_topics"] = []
    return {}, "Automatic Evaluation: MCQ Only. Assessed product knowledge.", None, None
