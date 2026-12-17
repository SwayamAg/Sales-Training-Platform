"""Personal remedial lessons: a video script written from one learner's own mistakes in one attempt.

The course's videos teach every topic to everyone. A remedial lesson is different: it goes through the
questions this learner got wrong, one topic at a time, in three beats:

  1. where it went wrong: the question, what they answered, what the brochure says;
  2. the rule again: the brochure's own sentence (and page), explained in plain words, with its figure;
  3. how to use it: how a strong agent says it to a customer, and a way to remember it.

The plain-words explanation and the memory tip come from the script model when it is available; every
figure it uses must appear in that topic's brochure sentences, or the offline wording is used for that
topic. The offline wording is built from the brochure sentence and the shared per-topic advice
(grounding/situations.py), so a lesson is always grounded and never empty."""
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from ..grounding.situations import GENERIC, SITUATIONS
from . import agent_llm
from .agent_llm import LLMUnavailable
from .scriptwriter import build_outputs, load_catalogue, pick_asset, slug

log = logging.getLogger(__name__)

MAX_TOPICS = 5  # about 40 seconds a topic: the lesson stays under five minutes
FIGURE = re.compile(r"(?:rs\.?\s?|₹\s?)?\d[\d,]*(?:\.\d+)?\s?(?:%|days?|months?|years?|times|lakhs?|crores?)?", re.I)
BG = {"type": "gradient", "gradient": {"from": "#060B18", "to": "#121E36", "direction": "diagonal"}}
BG_TEACH = {"type": "gradient", "gradient": {"from": "#080E1E", "to": "#17233D", "direction": "diagonal"}}


def _figures(text: str) -> set:
    """Figures in a canonical form: "Rs. 20,000", "Rs 20000" and "₹20,000" are one figure; "12 months" and
    "12 month" too."""
    out = set()
    for m in FIGURE.finditer(text or ""):
        raw = m.group(0).lower()
        if not any(c.isdigit() for c in raw):
            continue
        value = re.sub(r"^(?:rs\.?|₹)\s?", "rs", re.sub(r"[\s,]", "", raw)).rstrip(".")
        out.add(re.sub(r"(days|months|years|lakhs|crores)$", lambda u: u.group(1)[:-1], value))
    return out


def _short(text: str, limit: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 1].rsplit(" ", 1)[0] + "…"


def _sentence_of(m: Dict[str, Any]) -> str:
    """The brochure sentence behind a question: its citation, else the quote inside its explanation."""
    if m.get("brochure_sentence"):
        return " ".join(str(m["brochure_sentence"]).split())
    quoted = re.search(r'"([^"]{20,})"', str(m.get("explanation") or ""))
    return quoted.group(1) if quoted else ""


def _tf_swap(m: Dict[str, Any]) -> Optional[Tuple[str, str]]:
    """(the brochure's figure, the wrong one in the statement) from a False statement's explanation."""
    found = re.search(r"brochure states (.+?), not (.+?)\.(?:\s+Brochure|\s*$)", str(m.get("explanation") or ""))
    return (found.group(1), found.group(2)) if found else None


def _what_happened(m: Dict[str, Any]) -> Tuple[str, str]:
    """(narration, the learner's answer as shown on screen) for one mistake."""
    given = " ".join(str(m.get("selected_answer") or "").split())
    right = " ".join(str(m.get("correct_answer") or "").split())
    kind = str(m.get("type") or "")
    if kind == "Scenario" or (kind not in ("MCQ", "FillBlank") and not m.get("options")):
        figure = m.get("figure") or ""
        if not given:
            return (f"You left the customer scenario on the {m['topic'].lower()} blank, so the customer got no answer.",
                    "(no answer)")
        note = str(m.get("grading_note") or "")
        if figure and note.startswith("figure correct"):
            problem = (f"You had the right figure, {figure}, but you did not explain to the customer what it means "
                       "for them.")
        elif figure:
            problem = f"Your answer did not give the brochure's figure, which is {figure}."
        else:
            problem = "Your answer did not cover the points the customer needed to hear."
        return f"In the customer scenario on the {m['topic'].lower()}, you wrote: {_short(given, 160)}. {problem}", _short(given, 60)
    if not given:
        return f"You left the question on the {m['topic'].lower()} blank. The answer is {right}.", "(no answer)"
    if m.get("format") == "TrueFalse" or kind == "TrueFalse":
        swap = _tf_swap(m)
        why = f" The statement said {swap[1]}, but the brochure says {swap[0]}." if swap else ""
        return (f"You marked a statement about the {m['topic'].lower()} as {given}. It is actually {right}.{why}",
                swap[1] if swap else given)
    return f"On the {m['topic'].lower()}, you answered {given}. The brochure says {right}.", given


def _offline_teaching(topic: str, sentences: List[str], figure: str) -> Dict[str, str]:
    situation, _words, advice = SITUATIONS.get(topic, GENERIC)
    rule = sentences[0] if sentences else ""
    plain = f"Here is the rule, in the brochure's own words: {rule}" if rule else f"Go back to the {topic.lower()} section of the brochure."
    tip = (f"Anchor it: {topic.lower()} goes with {figure}. Say the two together a few times, out loud, until they "
           "come as a pair." if figure else
           f"Before your retake, explain the {topic.lower()} out loud in one simple sentence.")
    how = advice.format(name="the customer", first="the customer", title="the plan", topic_lower=topic.lower())
    said = ""
    if rule:
        spoken = re.sub(r"^[A-Z][\w\s-]{2,40}:\s*", "", rule)  # drop a "Suicide exclusion:" style label
        said = f' For example: "Under this plan, {spoken[:1].lower() + spoken[1:]}"'
    return {"plain_words": plain, "memory_tip": tip, "with_a_customer": how + said, "how_to": how}


SYSTEM = ("You are a patient sales trainer for Indian life insurance. You re-teach a learner the points they got "
          "wrong, using ONLY the brochure sentences given. Never add figures, rules or benefits that are not in them.")


async def _model_teaching(topics: List[Dict[str, Any]], policy_title: str) -> Dict[str, Dict[str, str]]:
    """{topic: {plain_words, memory_tip, with_a_customer}} from the script model; topics that fail the
    figure check are left out (they get the offline wording)."""
    blocks = []
    for t in topics:
        wrong = "; ".join(f"answered '{_short(x['selected_answer'] or 'nothing', 80)}', correct '{_short(x['correct_answer'], 80)}'"
                          for x in t["mistakes"])
        blocks.append(f"Topic: {t['topic']}\nBrochure: " + " ".join(t["sentences"]) + f"\nLearner's mistakes: {wrong}")
    prompt = (f"Product: {policy_title}\n\n" + "\n\n".join(blocks) + "\n\n"
              "For EACH topic, write for the learner (address them as 'you'):\n"
              "- plain_words: 2-3 short spoken sentences explaining the rule in everyday words, with its exact figure, "
              "and why their answer was not right;\n"
              "- memory_tip: one sentence, a simple way to remember the figure or rule;\n"
              "- with_a_customer: 1-2 sentences an agent would actually say to a customer about it.\n"
              'Return JSON: {"topics": [{"topic": str, "plain_words": str, "memory_tip": str, "with_a_customer": str}]}')
    data = await agent_llm.complete_json("script", SYSTEM, prompt)
    items = data.get("topics") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise LLMUnavailable("The script model did not return the topics")
    out: Dict[str, Dict[str, str]] = {}
    by_name = {t["topic"].lower(): t for t in topics}
    for item in items:
        if not isinstance(item, dict):
            continue
        t = by_name.get(str(item.get("topic") or "").strip().lower())
        fields = {k: " ".join(str(item.get(k) or "").split()) for k in ("plain_words", "memory_tip", "with_a_customer")}
        if not t or not all(fields.values()):
            continue
        allowed = _figures(" ".join(t["sentences"]))
        if _figures(" ".join(fields.values())) - allowed:  # an invented or misremembered figure
            log.info("remedial: model wording for %s used figures not in the brochure; offline wording used", t["topic"])
            continue
        out[t["topic"]] = fields
    return out


def group_by_topic(mistakes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    topics: Dict[str, Dict[str, Any]] = {}
    for m in mistakes:
        topic = (m.get("topic") or "General").strip() or "General"
        t = topics.setdefault(topic, {"topic": topic, "mistakes": [], "sentences": [], "pages": [], "figure": ""})
        t["mistakes"].append(m)
        sentence = _sentence_of(m)
        if sentence and sentence not in t["sentences"]:
            t["sentences"].append(sentence)
        if m.get("page_number") and m["page_number"] not in t["pages"]:
            t["pages"].append(m["page_number"])
        swap = _tf_swap(m) if (m.get("format") == "TrueFalse" or m.get("type") == "TrueFalse") else None
        if swap and not t["figure"]:
            t["figure"] = swap[0]
        if not t["figure"]:
            t["figure"] = m.get("figure") or (m["correct_answer"] if m.get("type") in ("FillBlank", "MCQ")
                                               and any(c.isdigit() for c in str(m.get("correct_answer") or ""))
                                               and len(str(m["correct_answer"])) <= 20 else "")
    # most marks lost first
    order = sorted(topics.values(), key=lambda t: -sum((x.get("marks") or 1) - (x.get("earned_marks") or 0) for x in t["mistakes"]))
    return order[:MAX_TOPICS]


async def write_lesson(brief: Dict[str, Any], engine: str = "auto") -> Tuple[Dict[str, Any], List[Dict[str, Any]], str]:
    """(lesson for the result page, scenes for the video, engine used)."""
    topics = group_by_topic(brief.get("mistakes") or [])
    if not topics:
        raise ValueError("There is nothing to revise: every question in this attempt was answered correctly.")
    policy = brief.get("policy_title") or brief.get("assessment_title") or "your policy"
    teaching: Dict[str, Dict[str, str]] = {}
    used = "template"
    if engine in ("auto", "llm"):
        try:
            teaching = await _model_teaching(topics, policy)
            used = "llm" if teaching else "template"
        except LLMUnavailable as exc:
            if engine == "llm":
                raise
            log.info("remedial: script model not used (%s)", exc)
    if teaching and len(teaching) < len(topics):
        used = "llm+template"

    lesson_topics = []
    for t in topics:
        teach = teaching.get(t["topic"]) or _offline_teaching(t["topic"], t["sentences"], t["figure"])
        lesson_topics.append({
            "topic": t["topic"], "figure": t["figure"], "pages": t["pages"], "brochure": t["sentences"],
            "what_went_wrong": [{"question": _short(m["prompt"], 220), "your_answer": m.get("selected_answer") or "", "shown": _what_happened(m)[1],
                                 "correct_answer": m.get("correct_answer") or "", "said": _what_happened(m)[0]}
                                for m in t["mistakes"]],
            **teach})
    name = (brief.get("learner_name") or "").split(" ")[0]
    lesson = {"title": f"Your revision: {brief.get('assessment_title') or policy}", "learner": name,
              "attempt_id": brief.get("attempt_id"), "score_percent": brief.get("score_percent"),
              "topics": lesson_topics, "engine": used}
    return lesson, scenes_for(lesson), used


def scenes_for(lesson: Dict[str, Any]) -> List[Dict[str, Any]]:
    cat = load_catalogue()
    topics = lesson["topics"]
    names = [t["topic"] for t in topics]
    listed = ", ".join(names[:-1]) + (f" and {names[-1]}" if len(names) > 1 else names[0])
    hello = f"Hi {lesson['learner']}. " if lesson.get("learner") else ""
    scenes = [{
        "purpose": "introduce_revision", "duration": None, "background": BG,
        "narration": (f"{hello}This lesson is made from your own assessment. You lost marks on {listed}. "
                      "We will go through each one: where it went wrong, the rule again, and how to say it to a customer."),
        "elements": [
            {"id": "title", "type": "text", "text": "Your personal revision", "position": "top_center", "style": "heading", "layer": 4},
            {"id": "visual", "type": "illustration", "asset": "target_01", "position": "center_left", "width": 220, "height": 220, "layer": 2},
            {"id": "topics", "type": "callout", "text": _short("Revise: " + listed, 90), "variant": "warning", "position": "bottom_center", "layer": 4}],
        "animations": [{"target": "title", "action": "fadeIn", "start": 0.0, "duration": 0.6},
                       {"target": "visual", "action": "fadeIn", "start": 0.4, "duration": 0.8},
                       {"target": "topics", "action": "fadeIn", "start": 1.2, "duration": 0.6}],
        "visual_cues": ["title", "visual", "topics"]}]

    for k, t in enumerate(topics, start=1):
        first = t["what_went_wrong"][0]
        heading = {"id": "heading", "type": "text", "text": t["topic"], "position": "top_center", "style": "heading", "layer": 4}
        said = " ".join(x["said"] for x in t["what_went_wrong"][:2])
        scenes.append({
            "purpose": f"mistake_{slug(t['topic'])}", "duration": None, "background": BG,
            "narration": f"Topic {k}: {t['topic']}. {said}",
            "elements": [heading,
                         {"id": "compare", "type": "comparison", "position": "center", "layer": 3, "items": [
                             {"label": "You answered", "value": _short(first["shown"] or "(no answer)", 40), "color": "#E5484D"},
                             {"label": "Brochure says", "value": _short(t["figure"] or first["correct_answer"], 40),
                              "highlighted": True, "color": "#30A46C"}]}],
            "animations": [{"target": "heading", "action": "fadeIn", "start": 0.0, "duration": 0.5},
                           {"target": "compare", "action": "fadeIn", "start": 0.5, "duration": 0.8}],
            "visual_cues": ["heading", "compare"]})
        page = f" Page {t['pages'][0]} of the brochure." if t.get("pages") else ""
        scenes.append({
            "purpose": f"reteach_{slug(t['topic'])}", "duration": None, "background": BG_TEACH,
            "narration": f"{t['plain_words']}{page} {t['memory_tip']}",
            "elements": [heading,
                         {"id": "visual", "type": "illustration", "asset": pick_asset(t["topic"], cat) or "lightbulb_01",
                          "position": "center_left", "width": 220, "height": 220, "layer": 2},
                         {"id": "rule", "type": "callout", "text": _short(t["memory_tip"], 90), "variant": "info",
                          "position": "bottom_center", "layer": 4}],
            "animations": [{"target": "heading", "action": "fadeIn", "start": 0.0, "duration": 0.5},
                           {"target": "visual", "action": "fadeIn", "start": 0.3, "duration": 0.8},
                           {"target": "rule", "action": "fadeIn", "start": 1.2, "duration": 0.6}],
            "visual_cues": ["heading", "visual", "rule"]})
        scenes.append({
            "purpose": f"customer_{slug(t['topic'])}", "duration": None, "background": BG_TEACH,
            "narration": f"Now, with a customer. {t['with_a_customer']}",
            "elements": [heading,
                         {"id": "visual", "type": "illustration", "asset": "advisor_01", "position": "center_left",
                          "width": 220, "height": 220, "layer": 2},
                         {"id": "say", "type": "callout", "text": _short(t.get("how_to") or t["with_a_customer"], 90), "variant": "success",
                          "position": "bottom_center", "layer": 4}],
            "animations": [{"target": "heading", "action": "fadeIn", "start": 0.0, "duration": 0.5},
                           {"target": "visual", "action": "fadeIn", "start": 0.3, "duration": 0.8},
                           {"target": "say", "action": "fadeIn", "start": 1.0, "duration": 0.6}],
            "visual_cues": ["heading", "visual", "say"]})

    pairs = [f"{t['topic']}: {t['figure']}" for t in topics if t.get("figure")]
    scenes.append({
        "purpose": "recap", "duration": None, "background": BG,
        "narration": ("To recap. " + (". ".join(pairs) + ". " if pairs else "")
                      + "Before you retake the assessment, explain each of these out loud in one or two sentences, "
                        "the way you would to a customer. When you can, you are ready."),
        "elements": [{"id": "recap_title", "type": "text", "text": "Before your retake", "position": "top_center", "style": "heading", "layer": 4},
                     {"id": "check", "type": "illustration", "asset": "checklist_01", "position": "center_left", "width": 220, "height": 220, "layer": 2},
                     {"id": "recap", "type": "callout", "text": _short("; ".join(pairs) or "Explain each topic out loud", 90),
                      "variant": "warning", "position": "bottom_center", "layer": 4}],
        "animations": [{"target": "recap_title", "action": "fadeIn", "start": 0.0, "duration": 0.5},
                       {"target": "check", "action": "fadeIn", "start": 0.3, "duration": 0.8},
                       {"target": "recap", "action": "fadeIn", "start": 1.0, "duration": 0.6}],
        "visual_cues": ["recap_title", "check", "recap"]})
    return scenes


def video_spec_for(lesson: Dict[str, Any], scenes: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[str]]:
    video_json, _audio, notes = build_outputs(f"remedial-attempt-{lesson.get('attempt_id') or 'x'}", lesson["title"], scenes)
    return video_json, notes
