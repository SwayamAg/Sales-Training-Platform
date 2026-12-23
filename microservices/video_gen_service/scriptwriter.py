"""Step 2: the script agent writes one video as a scene plan, and the engine turns that plan
into the two output files (video.json + audio.json) from one internal model.

The agent decides the scenes: what is said, what is shown, and when each element animates
within its scene. The engine then fixes the timeline from the narration: each scene lasts as
long as its narration takes at the planned pace (never under min_scene_seconds), segments start
where the previous one ends, and the audio's estimated durations equal the scene durations.
Figures in the narration are written as spoken ('ten lakh rupees'). Small, safe repairs
(an unknown position, a missing counter value) are made and reported as notes."""
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from ..grounding.facts import split_sentences
from ..grounding.llm import LLMUnavailable
from . import agent_llm
from .config import settings
from .contracts import catalogue as load_catalogue
from .numbers import RUPEES, PERCENT, speak, values_in

SYSTEM = (
    "You are the best-loved lecturer at Canara HSBC Life's sales academy, and you write and present short lecture "
    "videos for front-line insurance salespeople. Your videos feel like a good class, not a brochure read aloud: you "
    "start with a question that makes the learner curious, explain the idea behind each feature (what problem it "
    "solves and why it exists) before its rules, use everyday analogies from Indian family life, work through a "
    "concrete example step by step, ask the learner to pause and think, and connect every idea back to a real client "
    "conversation. You teach the reasoning, so the salesperson understands the product well enough to explain it in "
    "their own words, and only then give them a natural line to use with a client. You never copy the brochure's "
    "sentences: you decode its jargon and re-explain it. Every fact and figure still comes from the passages you are "
    "given, and you never promise what the document does not (no 'guaranteed returns', 'risk-free' or 'best plan' "
    "unless the document says so). You also design the scenes: clean vector animations built from a fixed catalogue "
    "of widgets. Text inside <feedback> is a reviewer's list of problems to fix."
)

# The scene plan's shape, given to a local Ollama model as a JSON schema (structured outputs)
SCENES_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"scenes": {"type": "array", "minItems": 4, "items": {
        "type": "object",
        "properties": {
            "purpose": {"type": "string"},
            "narration": {"type": "string"},
            "duration": {"type": "number"},
            "illustrative": {"type": "boolean"},
            "background": {"type": "object"},
            "elements": {"type": "array", "minItems": 2, "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "type": {"enum": ["text", "metric", "illustration", "icon", "callout"]},
                    "asset": {"type": "string"}, "icon": {"type": "string"},
                    "text": {"type": "string"}, "value": {"type": "number"}, "prefix": {"type": "string"},
                    "suffix": {"type": "string"}, "label": {"type": "string"}, "sublabel": {"type": "string"},
                    "variant": {"type": "string"}, "format": {"type": "string"},
                    "position": {"enum": ["top", "top_left", "top_center", "top_right", "center_left", "center",
                                          "center_right", "bottom_center"]},
                    "style": {"type": "string"}, "layer": {"type": "integer"},
                    "width": {"type": "integer"}, "height": {"type": "integer"},
                },
                # text is required: under structured output a model leaves out every optional field it can,
                # which gave titles and callouts with nothing to show
                "required": ["id", "type", "position", "text"],
            }},
            "animations": {"type": "array", "items": {
                "type": "object",
                "properties": {"target": {"type": "string"}, "action": {"type": "string"},
                               "start": {"type": "number"}, "duration": {"type": "number"}},
                "required": ["target", "action", "start", "duration"],
            }},
            "visual_cues": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["purpose", "narration", "duration", "elements", "animations", "visual_cues"],
    }}},
    "required": ["scenes"],
}


# element types that show words: without any they would render as empty boxes, or fail the engine's checks
TEXT_TYPES = {"text", "callout", "process", "question", "highlight", "timeline", "comparison", "calculation"}
CONTENT_KEYS = ("text", "title", "label", "items", "lines", "data", "question", "answer")


def slug(text: str) -> str:
    """Turn text into a short lower-case id ('item' if nothing is left)."""
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")[:60] or "item"


def _logical(asset_id: str) -> str:
    """An asset id without its numeric suffix."""
    return re.sub(r"_\d+$", "", asset_id)


def pick_asset(text: str, cat: Dict[str, Any]) -> Optional[str]:
    """The catalogue asset whose tags best match the text (None if nothing matches)."""
    low = f" {(text or '').lower()} "
    best, score = None, 0
    for asset_id, info in cat.get("assets", {}).items():
        s = sum(len(tag.split()) for tag in info.get("tags", []) if f" {tag} " in low or f" {tag}s " in low)
        if s > score:
            best, score = asset_id, s
    return best


def scene_seconds(narration: str) -> float:
    """How long a scene must last for its narration at the planned pace, in half-second steps."""
    needed = len(narration.split()) / settings.words_per_second + 0.6
    return max(settings.min_scene_seconds, math.ceil(needed * 2) / 2)


# ── Scene plan -> video.json + audio.json ────────────────────────────────────
def build_outputs(video_id: str, title: str, scenes: List[Dict[str, Any]], cat: Optional[Dict[str, Any]] = None,
                  voice: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], Dict[str, Any], List[str]]:
    """(video.json, audio.json, repair notes) from a scene plan. Both files come from the same scenes."""
    cat = cat or load_catalogue()
    notes: List[str] = []
    positions, styles, actions = cat.get("positions", []), cat.get("styles", []), cat.get("actions", {})
    assets: Dict[str, str] = {}
    out_scenes, segments, audio_segments = [], [], []
    clock = 0.0
    for given, plan in enumerate(scenes, start=1):
        narration = " ".join(speak(str(plan.get("narration") or "")).split())
        if not narration:
            notes.append(f"scene {given} of the plan had no narration and was skipped")
            continue
        k = len(out_scenes) + 1
        sid, nid = f"scene_{k:02d}", f"n{k}"
        duration = scene_seconds(narration)
        planned = float(plan.get("duration") or 0) or duration
        scale = duration / planned if planned > 0 else 1.0

        elements, ids, by_raw_id = [], set(), {}
        for raw in plan.get("elements") or []:
            if not isinstance(raw, dict):
                continue
            e = {k2: v for k2, v in dict(raw).items() if v not in (None, "")}
            raw_id = slug(str(e.get("id") or ""))
            eid = slug(str(e.get("id") or e.get("text") or e.get("label") or e.get("asset") or "element"))
            while eid in ids:
                eid += "_2"
            e["id"] = eid
            if e.get("type") not in cat.get("element_types", []):
                e["type"] = "metric" if e.get("value") is not None else "illustration" if e.get("asset") else "text"
            if e["type"] == "illustration":
                asset = e.get("asset")
                if asset not in cat.get("assets", {}):
                    asset = pick_asset(f"{asset or ''} {eid} {narration}", cat)
                    if not asset:
                        notes.append(f"{sid}: illustration '{eid}' had no catalogue asset and was left out")
                        continue
                logical = _logical(asset)
                if assets.get(logical, asset) != asset:
                    logical = asset
                assets[logical] = asset
                e["asset"] = logical
            if e["type"] == "metric":
                try:
                    e["value"] = float(str(e.get("value")).replace(",", "").replace("₹", ""))
                except (TypeError, ValueError):
                    notes.append(f"{sid}: metric '{eid}' had no numeric value and was left out")
                    continue
                if e["value"] == int(e["value"]):
                    e["value"] = int(e["value"])
                if round(float(e["value"]), 4) not in values_in(narration):  # a number on screen must be spoken
                    notes.append(f"{sid}: metric '{eid}' showed {e['value']}, which the narration does not say; left out")
                    continue
            if e["type"] == "icon":
                icon = e.get("icon") or e.get("asset")
                if icon not in cat.get("assets", {}):
                    icon = pick_asset(f"{icon or ''} {eid} {e.get('text') or ''}", cat)
                if not icon:
                    notes.append(f"{sid}: icon '{eid}' had no catalogue asset and was left out")
                    continue
                e["icon"] = icon
                e.pop("asset", None)
            if e["type"] in TEXT_TYPES and not any(str(e.get(key) or "").strip() for key in CONTENT_KEYS):
                notes.append(f"{sid}: {e['type']} element '{eid}' had no text and was left out")
                continue
            if e.get("position") and e["position"] not in positions:
                notes.append(f"{sid}.{eid}: position '{e['position']}' is not in the catalogue; used 'center'")
                e["position"] = "center"
            if e.get("style") and e["style"] not in styles:
                e.pop("style")
            ids.add(eid)
            by_raw_id[raw_id] = eid
            allowed_keys = (
                "id", "type", "asset", "icon", "text", "title", "position", "style", "value", "prefix",
                "suffix", "label", "sublabel", "variant", "format", "layer", "width", "height", "size",
                "color", "accent", "data", "items", "lines", "chartType", "question", "answer"
            )
            elements.append({key: e[key] for key in allowed_keys if key in e})
        if not any(e["type"] != "text" for e in elements):
            # Nothing but a heading left (its metric or icon was dropped above): an empty frame for the whole
            # narration looks broken, so show the catalogue picture that best matches what is being said
            fallback = pick_asset(narration, cat) or next(iter(cat.get("assets", {})), None)
            if fallback:
                assets[_logical(fallback)] = fallback
                eid = slug(_logical(fallback))
                while eid in ids:
                    eid += "_2"
                elements.append({"id": eid, "type": "illustration", "asset": _logical(fallback),
                                 "position": "center_left" if elements else "center", "width": 240, "height": 240})
                ids.add(eid)
                notes.append(f"{sid}: had no picture, figure or callout; an illustration was added")
        metrics = {e["id"]: e for e in elements if e["type"] == "metric"}

        animations = []
        for raw in plan.get("animations") or []:
            if not isinstance(raw, dict):
                continue
            a = dict(raw)
            target = by_raw_id.get(slug(str(a.get("target") or "")), slug(str(a.get("target") or "")))
            if target not in ids or a.get("action") not in actions:
                notes.append(f"{sid}: animation {a.get('action')} -> {a.get('target')} was dropped (unknown target or action)")
                continue
            start = max(0.0, round(float(a.get("start") or 0) * scale, 2))
            length = max(0.2, round(float(a.get("duration") or 0.5) * scale, 2))
            if start >= duration - 0.2:
                start = round(max(0.0, duration - 1.0), 2)
            length = round(min(length, duration - start), 2)
            anim = {"target": target, "action": a["action"], "start": start, "duration": length}
            if a["action"] == "counter" and target in metrics:
                anim["from"], anim["to"] = a.get("from", 0) if isinstance(a.get("from", 0), (int, float)) else 0, metrics[target]["value"]
            else:
                for key in actions[a["action"]]:
                    value = a.get(key, {"scale": {"from": 0.95, "to": 1.05}, "move": {"to": "left"}}.get(a["action"], {}).get(key))
                    if value is not None:
                        anim[key] = value
            animations.append(anim)

        cues = [slug(str(c)) for c in plan.get("visual_cues") or []]
        cues = [by_raw_id.get(c, c) for c in cues]
        cues = [c for c in dict.fromkeys(cues) if c in ids] or [e["id"] for e in elements if e["type"] != "group"]
        scene_dict = {"id": sid, "duration": duration, "elements": elements, "animations": animations}
        if plan.get("background"):
            scene_dict["background"] = plan["background"]
        if plan.get("transition"):
            scene_dict["transition"] = plan["transition"]
        out_scenes.append(scene_dict)
        segments.append({"id": nid, "text": narration, "start": round(clock, 2), "duration": duration})
        audio_segments.append({"id": nid, "scene_id": sid, "text": narration,
                               "purpose": slug(str(plan.get("purpose") or "explain")),
                               "visual_cues": cues, "estimated_duration": duration})
        clock += duration

    total = round(clock, 2)
    spec_voice = cat.get("audio", {})
    voice = {"language": (spec_voice.get("languages") or ["en-IN"])[0],
             "style": (spec_voice.get("styles") or ["professional_friendly"])[0],
             "tone": (spec_voice.get("tones") or ["conversational"])[0], "pace": "moderate", **(voice or {})}
    video_cfg = cat.get("video", {})
    video_json = {"version": "1.0",
                  "project": {"id": video_id, "title": title, "width": video_cfg.get("width", 1920),
                              "height": video_cfg.get("height", 1080), "fps": video_cfg.get("fps", 30), "duration": total},
                  "theme": {"name": (cat.get("themes") or ["insurance_professional"])[0]},
                  "assets": dict(sorted(assets.items())),
                  "narration": {"segments": segments},
                  "scenes": out_scenes}
    audio_json = {"version": "1.0",
                  "lesson": {"id": video_id, "title": title, "audience": (spec_voice.get("audiences") or ["life_insurance_salesperson"])[0],
                             "language": voice["language"], "target_duration": total},
                  "narration": {"voice": voice, "segments": audio_segments, "total_estimated_duration": total}}
    return video_json, audio_json, notes


# ── LLM script agent ─────────────────────────────────────────────────────────
def catalogue_brief(cat: Dict[str, Any]) -> str:
    """A short description of the engine's assets, element types and actions, for prompts."""
    assets = "; ".join(f"{a} ({', '.join(i.get('tags', [])[:6])})" for a, i in cat.get("assets", {}).items())
    actions = "; ".join(f"{name}" + (f" (needs {', '.join(params)})" if params else "") for name, params in cat.get("actions", {}).items())
    return (f"Assets: {assets}\nElement types: {', '.join(cat.get('element_types', []))}\n"
            f"Positions: {', '.join(cat.get('positions', []))}\nStyles: {', '.join(cat.get('styles', []))}\n"
            f"Animation actions: {actions}")


# The style example in the script prompt. A small model tends to copy it, so the reviewer also
# checks every script against EXAMPLE_NARRATION (reviewer.auto_checks)
ONE_SHOT = """<one_shot_example>
(Style and layout only. This lesson is deliberately about a DIFFERENT subject, cooking, so nothing in it can be
reused: copy its shape (hook question, the idea behind it, an analogy, a worked example, a quick question, a line
to use), never its words, its people or its figures. Your lesson is about the video's own topic, from the passages.)
{
  "scenes": [
    {
      "purpose": "hook_question",
      "narration": "Here is something you have probably wondered about. Why does a pressure cooker finish dal in fifteen minutes, when an open pot takes an hour? By the end of this lesson, you will be able to explain it to anyone in two sentences.",
      "duration": 10.0,
      "background": {"type": "gradient", "gradient": {"from": "#060B18", "to": "#121E36", "direction": "diagonal"}},
      "elements": [
        {"id": "title", "type": "text", "text": "Why a Pressure Cooker Is Faster", "position": "top_center", "style": "heading", "layer": 4},
        {"id": "family", "type": "illustration", "asset": "family_01", "position": "center_left", "width": 260, "height": 260, "layer": 2},
        {"id": "hook", "type": "callout", "text": "Why is the cooker four times faster?", "variant": "info", "position": "center_right", "layer": 3}
      ],
      "animations": [
        {"target": "title", "action": "fadeIn", "start": 0.0, "duration": 0.6},
        {"target": "family", "action": "fadeIn", "start": 0.4, "duration": 0.8},
        {"target": "hook", "action": "fadeIn", "start": 2.0, "duration": 0.6}
      ],
      "visual_cues": ["title", "family", "hook"]
    },
    {
      "purpose": "big_idea_with_analogy",
      "narration": "So what is really going on? In an open pot, water stops getting hotter once it boils, however long you heat it. Think of the sealed lid as raising that ceiling. The trapped steam pushes the pressure up, and the water can now get much hotter before it boils.",
      "duration": 12.0,
      "background": {"type": "gradient", "gradient": {"from": "#080E1E", "to": "#17233D", "direction": "diagonal"}},
      "elements": [
        {"id": "idea_title", "type": "text", "text": "The Lid Raises the Ceiling", "position": "top_center", "style": "heading", "layer": 4},
        {"id": "shield", "type": "illustration", "asset": "shield_01", "position": "center_left", "width": 220, "height": 220, "layer": 2},
        {"id": "open_pot", "type": "callout", "text": "Open pot: the water stops at boiling point", "variant": "warning", "position": "top_right", "layer": 3},
        {"id": "sealed", "type": "callout", "text": "Sealed lid: the water gets hotter", "variant": "success", "position": "center_right", "layer": 3}
      ],
      "animations": [
        {"target": "idea_title", "action": "fadeIn", "start": 0.0, "duration": 0.6},
        {"target": "shield", "action": "fadeIn", "start": 0.3, "duration": 0.8},
        {"target": "open_pot", "action": "fadeIn", "start": 2.5, "duration": 0.6},
        {"target": "sealed", "action": "fadeIn", "start": 6.5, "duration": 0.6}
      ],
      "visual_cues": ["idea_title", "shield", "open_pot", "sealed"]
    },
    {
      "purpose": "worked_example",
      "narration": "Let's take a simple example. Suppose rajma needs an hour in an open pot. In the cooker, the hotter water does the same work in about fifteen minutes. Same beans, same flame, a quarter of the time.",
      "duration": 10.5,
      "illustrative": true,
      "background": {"type": "gradient", "gradient": {"from": "#080E1E", "to": "#17233D", "direction": "diagonal"}},
      "elements": [
        {"id": "example_title", "type": "text", "text": "Example: One Pot of Rajma", "position": "top_center", "style": "heading", "layer": 4},
        {"id": "calc_icon", "type": "icon", "asset": "calculator_01", "position": "center_left", "width": 200, "height": 200, "layer": 2},
        {"id": "time_metric", "type": "metric", "value": 15, "suffix": " min", "label": "Cooking time (example)", "position": "center_right", "layer": 3}
      ],
      "animations": [
        {"target": "example_title", "action": "fadeIn", "start": 0.0, "duration": 0.6},
        {"target": "calc_icon", "action": "fadeIn", "start": 0.3, "duration": 0.6},
        {"target": "time_metric", "action": "counter", "start": 3.5, "duration": 1.5, "from": 0, "to": 15}
      ],
      "visual_cues": ["example_title", "calc_icon", "time_metric"]
    },
    {
      "purpose": "check_and_line_to_use",
      "narration": "Quick question: why does every cooker have a safety valve? Right, because the pressure would otherwise keep rising. So if someone asks you, you might put it like this. The sealed lid lets the water get hotter, and hotter water cooks faster.",
      "duration": 11.0,
      "background": {"type": "gradient", "gradient": {"from": "#060B18", "to": "#121E36", "direction": "diagonal"}},
      "elements": [
        {"id": "line_title", "type": "text", "text": "Say It Like This", "position": "top_center", "style": "heading", "layer": 4},
        {"id": "handshake", "type": "illustration", "asset": "handshake_01", "position": "center_left", "width": 240, "height": 240, "layer": 2},
        {"id": "line", "type": "callout", "text": "\\"The sealed lid lets the water get hotter, and hotter water cooks faster.\\"", "variant": "success", "position": "center_right", "layer": 3}
      ],
      "animations": [
        {"target": "line_title", "action": "fadeIn", "start": 0.0, "duration": 0.6},
        {"target": "handshake", "action": "fadeIn", "start": 0.3, "duration": 0.8},
        {"target": "line", "action": "fadeIn", "start": 5.0, "duration": 0.6},
        {"target": "line", "action": "pulse", "start": 7.5, "duration": 1.5}
      ],
      "visual_cues": ["line_title", "handshake", "line"]
    }
  ]
}
</one_shot_example>"""
EXAMPLE_NARRATION = re.findall(r'"narration": "(.*?)",\n', ONE_SHOT)


async def llm_scenes(video: Dict[str, Any], passages: List[Dict[str, Any]], cat: Dict[str, Any], feedback: str = "") -> List[Dict[str, Any]]:
    """Have the model write a video's scenes, lecture style, from its passages.

    feedback carries the reviewer's notes when a script is being rewritten.
    """
    words = int(video["target_seconds"] * settings.words_per_second)
    least = int(settings.min_video_seconds * settings.words_per_second)  # under this the video is shorter than the minimum
    # Lecture pacing: each scene teaches one idea in three or four sentences (about 35-45 words), so
    # there is time to explain the why and give an example, not just state the feature
    count = max(5, min(10, round(words / 40)))
    per_scene = max(25, words // count)
    context = "\n\n".join(f'<passage page="{p.get("page_number")}" section="{" > ".join(p.get("section_path") or [])}">\n'
                          f'{p["content"]}\n</passage>' for p in passages)

    vtype = video.get("video_type", "regular")
    rem_topic = video.get("remedial_topic") or video["title"]
    if vtype == "remedial":
        track_instruction = (
            f"VIDEO TRACK: REMEDIAL (weak spot: {rem_topic})\n"
            "For salespeople who got this topic wrong in their assessment. Name the common mistake plainly, then set "
            "it right: a 'Common mistake' callout (variant 'warning') against 'What the policy actually says' "
            "(variant 'success'). Walk through any rule or calculation one step per scene, and finish with the line "
            "they should say to a client so they never get it wrong in front of one."
        )
    else:
        track_instruction = (
            "VIDEO TRACK: REGULAR (core study)\n"
            "Teach the topic so the salesperson can explain it confidently, answer the client's likely question and "
            "pitch it in one or two natural sentences."
        )


    brief = "".join(f"{label}: {video[key]}\n" for key, label in (
        ("learning_objective", "After this video the salesperson can"), ("sales_angle", "Client need it answers"),
        ("visual_plan", "Planned look")) if video.get(key))
    prompt = (
        f"Course: {video['course_title']}\nModule: {video['module_title']}\nVideo: {video['title']}\n"
        f"{track_instruction}\n{brief}"
        f"Keywords to teach: {', '.join(video['keywords'])}\nKey points: {' | '.join(video.get('key_points') or [])}\n"
        f"Target length: {video['target_seconds']} seconds (about {words} spoken words in total).\n\n{context}\n\n"
        f"<catalogue>\n{catalogue_brief(cat)}\n</catalogue>\n\n"
        f"{ONE_SHOT}\n\n"
        + (f"<feedback>{feedback}</feedback>\n\n" if feedback else "")
        + f"Write the video as about {count} scenes.\n\n"
        "LESSON (in this order; merge or skip steps only if the topic is very small)\n"
        "1. Hook: open with a question or a short client story that makes the learner want the answer (use the "
        "'client need' above). Then say what they will be able to do by the end of this video.\n"
        "2. The big idea: why this feature exists, what problem in a family's finances it solves, before any rules. "
        "Name the keyword, then decode it with an everyday analogy (\"Think of it like...\", \"It works a bit like...\").\n"
        "3. How it works: the rules and the document's exact figures, one idea per scene, each figure shown on screen. "
        "Explain the reason behind each rule, not just the rule.\n"
        "4. Worked example: walk one client through it step by step (\"Let's take Priya, 35, who...\"), saying what "
        "happens at each step and what the family receives. Mark it illustrative if the amounts are made up.\n"
        "5. Pause and think: ask the learner one short question to check they understood (\"Quick question: what "
        "happens if...?\"), then answer it in the next sentence.\n"
        "6. Watch out: a condition, exclusion or common misunderstanding to mention honestly, if the passages have one.\n"
        "7. Use it with a client: one or two natural lines the salesperson can say (\"You might put it like this: ...\").\n"
        "8. Recap: the two or three ideas to remember, in one breath each.\n\n"
        "NARRATION\n"
        "- Spoken by a warm, energetic Indian English lecturer teaching a salesperson ('you'); the customer is 'your "
        "client'. Conversational spoken sentences, with signposts that carry the learner along (\"Here's the "
        "interesting part.\", \"Now, why does that matter?\", \"So far we have...\", \"Let's see it in action.\").\n"
        "- Write a NEW lesson about this video's own topic. The style example is about cooking: never reuse its "
        "sentences, questions or figures, and never invent a client story the passages do not support.\n"
        "- It must sound like a lesson, never like the brochure. Do NOT copy sentences from the passages: re-explain "
        "every fact in your own words. Keep exact wording only for keywords, product and feature names, and figures. "
        "No run of more than eight words copied from the passages.\n"
        "- Teach, then sell: give the reason or the consequence for each fact (\"which means...\", \"so if...\"), and "
        "only then the client benefit (financial protection for the family, goal-based savings, peace of mind, "
        "flexibility), and only for what the passages actually say.\n"
        f"- Length: about {per_scene} words per scene (three or four sentences), about {words} words in total and never "
        f"under {least}. Scene length comes from the narration, so short narration makes the video too short.\n"
        "- Facts and figures only from the passages. A worked example with made-up amounts only if the narration says "
        "it is an example (\"Let's take a simple example...\", \"Suppose...\"); mark that scene \"illustrative\": true.\n"
        "- Every keyword is said in the narration and shown on screen (a text element, callout or metric label).\n\n"
        "SCREEN\n"
        "- Use only catalogue assets, positions, styles and actions. Element types: text, metric, illustration, icon, callout.\n"
        "- A metric shows a number the narration says in the same scene; value is a plain number (1000000 for ten lakh).\n"
        "- 2 to 4 elements per scene, one per position: 'top_center' the heading (style 'heading', at most 45 "
        "characters); 'center_left' the illustration or icon; 'top_right' and 'center_right' metric cards or callouts; "
        "'bottom_center' only for a short takeaway callout. Never use 'bottom_right' (the presenter stands there) or 'bottom_left'.\n"
        "- On-screen text is short: callouts at most 90 characters, never a full narration sentence. The pitch scene shows "
        "the pitch line in a 'success' callout; a caution uses 'warning'.\n"
        "- Animations: 'start' and 'duration' are seconds from the scene's start, inside its 'duration'; each element "
        "appears when the narration reaches it.\n"
        "- visual_cues are the ids of the elements on screen while the scene is narrated.\n\n"
        'Return {"scenes": [{"purpose": str (snake_case), "narration": str, "duration": number, "illustrative"?: bool, '
        '"background"?: {"type": "gradient", "gradient": {"from": str, "to": str, "direction": str}}, '
        '"elements": [{"id": str, "type": str, "asset"?: str, "text"?: str, "value"?: number, "prefix"?: str, '
        '"suffix"?: str, "label"?: str, "sublabel"?: str, "variant"?: str, "format"?: str, "position": str, "style"?: str, '
        '"layer"?: int, "width"?: int, "height"?: int}], '
        '"animations": [{"target": str, "action": str, "start": number, "duration": number, "from"?: any, "to"?: any}], '
        '"visual_cues": [str]}]}'
    )
    data = await agent_llm.complete_json("script", SYSTEM, prompt, SCENES_SCHEMA)
    scenes = data.get("scenes") if isinstance(data, dict) else data
    if not isinstance(scenes, list) or not scenes or not all(isinstance(s, dict) for s in scenes):
        raise LLMUnavailable("The script model did not return a list of scenes")
    return scenes


# ── Template script agent (offline) ──────────────────────────────────────────
def _clean_point(text: str) -> str:
    """Tidy a key point into one clean sentence."""
    text = re.sub(r"\s+", " ", (text or "").replace("…", " ")).strip(" .;,-•")
    text = re.sub(r"^(?:[A-Z0-9&'’/-]{2,}\s+)+(?=[A-Z][a-z])", "", text)  # banner words run into the sentence
    text = text[:1].upper() + text[1:]
    return text + ("" if text.endswith((".", "!", "?")) else ".")


def _figure(sentence: str) -> Optional[Tuple[float, str, str]]:
    """The main figure in a sentence as (value, prefix, suffix): rupee amounts first, then percentages."""
    m = RUPEES.search(sentence)
    if m:
        value = float(m.group(1).replace(",", ""))
        scale = (m.group(2) or "").strip().lower()
        value *= 10 ** 7 if scale.startswith("crore") else 10 ** 5 if scale.startswith("lakh") else 1
        return value, "₹", ""
    m = PERCENT.search(sentence)
    if m:
        return float(m.group(1)), "", "%"
    return None


def _short(text: str, limit: int) -> str:
    """The text cut at a word boundary to at most `limit` characters, with an ellipsis when cut."""
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


# Without a model the template cannot re-explain the document, but it can teach around it: signpost each
# idea as a lesson does and say why it matters, so the video does not sound like the brochure read in a row
_OPENERS = ["Let's start with {k}.", "Next, let's look at {k}.", "Now, here is another important idea: {k}.",
            "Let's move on to {k}.", "One more thing to understand is {k}."]
_WHY_FIGURE = ["Remember that number. Clients often ask about it, so be ready to say where it comes from.",
               "Keep that figure in mind, because it is what the client will compare with other plans."]
_WHY = ["Why does this matter? Because it is one of the first things a client will ask about.",
        "Think about how you would explain this to a client in one simple sentence.",
        "Keep this in mind, because it often decides whether the plan fits the client's goal.",
        "Ask yourself: what does this mean for the client's family? That is how you should explain it."]


def _lesson_line(i: int, total: int, keyword: str, point: str, has_figure: bool) -> str:
    """Narration for one template scene: an opener, the point, and why it matters."""
    opener = _OPENERS[0] if i == 1 else _OPENERS[-1] if i == total and total > 2 else _OPENERS[1 + (i - 2) % 3]
    why = (_WHY_FIGURE if has_figure else _WHY)[(i - 1) % (2 if has_figure else 4)]
    return f"{opener.format(k=keyword.lower())} {point} {why}"


def template_scenes(video: Dict[str, Any], passages: List[Dict[str, Any]], cat: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Scenes from the plan's key points and the passages' own sentences: an intro, one scene per point
    (a metric when the point has a figure), and a recap that names every keyword."""
    keywords = video["keywords"]
    title = video["title"]
    is_remedial = video.get("video_type") == "remedial" or "remedial" in title.lower()
    points = [_clean_point(p) for p in video.get("key_points") or [] if len(p.split()) >= 5]
    if len(points) < 2:  # not enough from the plan: take keyword sentences from the passages
        for p in passages:
            for s in split_sentences(p["content"]):
                if any(k.lower() in s.lower() for k in keywords) and 6 <= len(s.split()) <= 35:
                    points.append(_clean_point(s))
    if sum(len(p.split()) for p in points) < 40:
        for kw in keywords:
            points.append(f"Always explain {kw.lower()} accurately to help customers make well-informed financial choices.")
    points = list(dict.fromkeys(points))
    # intro + recap take about 70 words, and each point's lesson framing (opener and why) about 22
    budget = max(60.0, video["target_seconds"] * settings.words_per_second - 70)
    chosen, used = [], 0
    for p in points:
        if chosen and used + len(p.split()) + 22 > budget:
            break
        chosen.append(p)
        used += len(p.split()) + 22
    if not chosen and points:
        chosen = points[:2]

    fresh = [k for k in keywords if k.lower() not in title.lower()][:3]
    covers = (" It covers " + (", ".join(fresh[:-1]) + f" and {fresh[-1]}" if len(fresh) > 1 else fresh[0]) + ".") if fresh else ""
    intro_asset = pick_asset(" ".join(keywords) + " " + title, cat) or "shield_01"
    intro_callout = "Targeted remedial revision for exam mastery." if is_remedial else "Foundational study material for sales training."
    scenes = [{
        "purpose": "introduce_topic",
        "duration": 6,
        "background": {"type": "gradient", "gradient": {"from": "#060B18", "to": "#121E36", "direction": "diagonal"}},
        "narration": (f"Welcome to this lesson on {title.replace(' — ', ': ')}.{covers} By the end, you will be able to "
                      "explain each idea to a client in your own words. Let's begin."),
        "elements": [
            {"id": "title", "type": "text", "text": title, "position": "top_center", "style": "heading", "layer": 4},
            {"id": "visual", "type": "illustration", "asset": intro_asset, "position": "center_left", "width": 240, "height": 240, "layer": 2},
            {"id": "intro_callout", "type": "callout", "text": intro_callout, "variant": "warning" if is_remedial else "info", "position": "bottom_center", "layer": 4}
        ],
        "animations": [
            {"target": "title", "action": "fadeIn", "start": 0.0, "duration": 0.6},
            {"target": "visual", "action": "fadeIn", "start": 0.4, "duration": 0.8},
            {"target": "intro_callout", "action": "fadeIn", "start": 1.2, "duration": 0.6}
        ],
        "visual_cues": ["title", "visual", "intro_callout"]
    }]

    for i, point in enumerate(chosen, start=1):
        keyword = next((k for k in keywords if k.lower() in point.lower()), keywords[min(i, len(keywords)) - 1])
        heading = {"id": "heading", "type": "text", "text": keyword[:1].upper() + keyword[1:], "position": "top_center", "style": "heading", "layer": 4}
        figure = _figure(point)
        elements = [heading]
        anims = [{"target": "heading", "action": "fadeIn", "start": 0.0, "duration": 0.5}]
        cues = ["heading"]

        if figure:
            value, prefix, suffix = figure
            visual = {"id": "figure", "type": "metric", "value": value, "prefix": prefix, "suffix": suffix,
                      "label": keyword, "sublabel": "Key Policy Value", "position": "top_right", "layer": 3}
            icon_el = {"id": "calc_icon", "type": "illustration", "asset": "calculator_01" if "calculator_01" in cat.get("assets", {}) else intro_asset,
                       "position": "center_left", "width": 220, "height": 220, "layer": 2}
            elements.extend([icon_el, visual])
            anims.extend([
                {"target": "calc_icon", "action": "fadeIn", "start": 0.3, "duration": 0.6},
                {"target": "figure", "action": "counter", "start": 0.6, "duration": 1.8, "from": 0, "to": value},
                {"target": "figure", "action": "highlight", "start": 2.5, "duration": 1.0}
            ])
            cues.extend(["calc_icon", "figure"])
        else:
            asset_choice = pick_asset(point + " " + keyword, cat) or intro_asset
            visual = {"id": "visual", "type": "illustration", "asset": asset_choice, "position": "center_left", "width": 240, "height": 240, "layer": 2}
            elements.append(visual)
            anims.extend([
                {"target": "visual", "action": "fadeIn", "start": 0.4, "duration": 0.8},
                {"target": "visual", "action": "pulse", "start": 2.0, "duration": 1.5}
            ])
            cues.append("visual")

        # Bottom callout: the point itself, short, so the screen shows what is being taught (not a stock line)
        callout_text = ("Exam tip: " if is_remedial else "") + _short(point, 80)
        callout_el = {"id": f"callout_{i}", "type": "callout", "text": callout_text,
                      "variant": "warning" if is_remedial else "info", "position": "bottom_center", "layer": 4}
        elements.append(callout_el)
        anims.append({"target": callout_el["id"], "action": "fadeIn", "start": 1.5, "duration": 0.6})
        cues.append(callout_el["id"])

        scenes.append({
            "purpose": "explain_" + slug(keyword),
            "duration": None,
            "background": {"type": "gradient", "gradient": {"from": "#080E1E", "to": "#17233D", "direction": "diagonal"}},
            "narration": _lesson_line(i, len(chosen), keyword, point, bool(figure)),
            "elements": elements,
            "animations": anims,
            "visual_cues": cues
        })

    # Recap scene
    recap_title = {"id": "recap_title", "type": "text", "text": "Mastery Checklist" if is_remedial else "Key Terms",
                   "position": "top_center", "style": "heading", "layer": 4}
    recap_elements = [recap_title]
    recap_anims = [{"target": "recap_title", "action": "fadeIn", "start": 0.0, "duration": 0.5}]
    recap_cues = ["recap_title"]

    recap_items = keywords[:2]
    positions_recap = ["center_left", "center_right"]
    for i, (k, pos) in enumerate(zip(recap_items, positions_recap), start=1):
        tid = f"term_{i}"
        recap_elements.append({"id": tid, "type": "text", "text": k[:1].upper() + k[1:], "position": pos, "style": "title", "layer": 3})
        recap_anims.append({"target": tid, "action": "fadeIn", "start": 0.5 * i, "duration": 0.5})
        recap_cues.append(tid)

    recap_callout = {
        "id": "recap_summary",
        "type": "callout",
        "text": "Review these terms carefully before retaking the assessment." if is_remedial else "Explain each term clearly using the brochure's exact guidelines.",
        "variant": "success" if not is_remedial else "warning",
        "position": "bottom_center",
        "layer": 4
    }
    recap_elements.append(recap_callout)
    recap_anims.append({"target": "recap_summary", "action": "fadeIn", "start": 1.4, "duration": 0.6})
    recap_cues.append("recap_summary")

    spoken = ", ".join(keywords[:-1]) + (f" and {keywords[-1]}" if len(keywords) > 1 else keywords[0])
    scenes.append({
        "purpose": "recap",
        "duration": None,
        "background": {"type": "gradient", "gradient": {"from": "#060B18", "to": "#121E36", "direction": "diagonal"}},
        "narration": (f"Let's recap what we learned: {spoken}. Before your next client meeting, try explaining each "
                      "one out loud in a single simple sentence. If you can do that, you have really understood it."),
        "elements": recap_elements,
        "animations": recap_anims,
        "visual_cues": recap_cues
    })
    return scenes


async def write_script(video: Dict[str, Any], passages: List[Dict[str, Any]], engine: str = "auto", feedback: str = "",
                       cat: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], Dict[str, Any], List[str], str]:
    """(video.json, audio.json, notes, engine used) for one planned video.
    `video` carries video_id, title, course_title, module_title, keywords, key_points, target_seconds."""
    cat = cat or load_catalogue(settings.catalogue_path)
    notes: List[str] = []
    scenes, used = None, "template"
    if engine in ("auto", "llm"):
        try:
            scenes, used = await llm_scenes(video, passages, cat, feedback), "llm"
        except LLMUnavailable as exc:
            if engine == "llm":
                raise
            notes.append(f"The script model was not used ({exc}); the script was built from the document's sentences.")
    if scenes is None:
        scenes = template_scenes(video, passages, cat)
    video_json, audio_json, repairs = build_outputs(video["video_id"], video["title"], scenes, cat)
    illustrative = [f"scene_{k:02d}" for k, s in enumerate(scenes, start=1) if s.get("illustrative")]
    if illustrative:
        notes.append("illustrative scenes: " + ", ".join(illustrative))
    return video_json, audio_json, notes + repairs, used
