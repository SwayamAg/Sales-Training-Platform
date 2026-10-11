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
    "You are an expert scriptwriter and instructional designer for Canara HSBC Life sales-training explainer videos. "
    "You write narration for the ear and design rich, visually engaging vector animation scenes built from a rich "
    "catalogue of pedagogical widgets (metrics, charts, callouts, comparisons, checklists, illustrations). Every fact and "
    "figure comes from the passages you are given. You author dual-track content: foundational study material for course "
    "learning and targeted diagnostic remedial videos for learners who fail specific assessment topics. "
    "Text inside <feedback> is a reviewer's list of problems to fix."
)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")[:60] or "item"


def _logical(asset_id: str) -> str:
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
            if e["type"] == "text" and not str(e.get("text") or "").strip():
                notes.append(f"{sid}: empty text element '{eid}' was left out")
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
        if not elements:
            fallback = pick_asset(narration, cat) or next(iter(cat.get("assets", {})), None)
            if fallback:
                assets[_logical(fallback)] = fallback
                elements = [{"id": slug(_logical(fallback)), "type": "illustration", "asset": _logical(fallback), "position": "center"}]
                ids = {elements[0]["id"]}
                notes.append(f"{sid}: had no usable elements; an illustration was added")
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
    assets = "; ".join(f"{a} ({', '.join(i.get('tags', [])[:6])})" for a, i in cat.get("assets", {}).items())
    actions = "; ".join(f"{name}" + (f" (needs {', '.join(params)})" if params else "") for name, params in cat.get("actions", {}).items())
    return (f"Assets: {assets}\nElement types: {', '.join(cat.get('element_types', []))}\n"
            f"Positions: {', '.join(cat.get('positions', []))}\nStyles: {', '.join(cat.get('styles', []))}\n"
            f"Animation actions: {actions}")


async def llm_scenes(video: Dict[str, Any], passages: List[Dict[str, Any]], cat: Dict[str, Any], feedback: str = "") -> List[Dict[str, Any]]:
    words = int(video["target_seconds"] * settings.words_per_second)
    least = int(30 * settings.words_per_second) + 10  # under this the video is shorter than 30 s
    count = max(4, min(10, round(words / 22)))
    per_scene = max(12, words // count)
    context = "\n\n".join(f'<passage page="{p.get("page_number")}" section="{" > ".join(p.get("section_path") or [])}">\n'
                          f'{p["content"]}\n</passage>' for p in passages)

    vtype = video.get("video_type", "regular")
    rem_topic = video.get("remedial_topic") or video["title"]
    if vtype == "remedial":
        track_instruction = (
            f"VIDEO TRACK: REMEDIAL REVISION VIDEO (Focus Topic: {rem_topic})\n"
            "This video is specifically targeted for learners who failed an assessment on this section.\n"
            "- Focus in depth on why learners make mistakes on this topic and clarify common misconceptions.\n"
            "- Directly contrast 'Common Misconception' vs 'Exact Policy Rule' using callouts with variant='warning' or 'danger' and 'success'.\n"
            "- Break down numerical calculations step-by-step (e.g. sum assured, grace period, surrender charges).\n"
            "- End with an actionable diagnostic checklist highlighting must-remember exam points."
        )
    else:
        track_instruction = (
            "VIDEO TRACK: REGULAR COURSE STUDY MATERIAL\n"
            "This video provides comprehensive foundational training covering definitions, eligibility, policy features, "
            "and benefits to prepare learners to pass their assessment MCQs."
        )

    one_shot = """<one_shot_example>
{
  "scenes": [
    {
      "purpose": "introduce_focal_concept",
      "narration": "Imagine a family that depends heavily on one person's income. Continuous financial protection is the cornerstone of household security.",
      "duration": 6.0,
      "background": {
        "type": "gradient",
        "gradient": {"from": "#060B18", "to": "#121E36", "direction": "diagonal"}
      },
      "elements": [
        {"id": "title", "type": "text", "text": "Who Depends on Your Income?", "position": "top_center", "style": "heading", "layer": 4},
        {"id": "family", "type": "illustration", "asset": "family_01", "position": "center_left", "width": 260, "height": 260, "layer": 2},
        {"id": "dependents_metric", "type": "metric", "value": 3, "suffix": " Dependents", "label": "Loved Ones Protected", "sublabel": "Spouse & 2 Children", "position": "top_right", "layer": 3},
        {"id": "anchor_card", "type": "metric", "value": 1, "suffix": " Breadwinner", "label": "Primary Income Earner", "sublabel": "100% Financial Dependency", "position": "center_right", "layer": 3},
        {"id": "callout_focus", "type": "callout", "text": "A family's stability relies on continuous financial protection.", "variant": "info", "position": "bottom_center", "layer": 4}
      ],
      "animations": [
        {"target": "title", "action": "fadeIn", "start": 0.0, "duration": 0.6},
        {"target": "family", "action": "fadeIn", "start": 0.2, "duration": 0.8},
        {"target": "dependents_metric", "action": "fadeIn", "start": 0.8, "duration": 0.6},
        {"target": "anchor_card", "action": "fadeIn", "start": 1.4, "duration": 0.6},
        {"target": "callout_focus", "action": "fadeIn", "start": 2.2, "duration": 0.6},
        {"target": "family", "action": "pulse", "start": 3.2, "duration": 2.0}
      ],
      "visual_cues": ["title", "family", "dependents_metric", "anchor_card", "callout_focus"]
    },
    {
      "purpose": "explain_numerical_calculation",
      "narration": "Let's say the family's annual income is ten lakh rupees. For ten years of income replacement, the required cover is one crore rupees.",
      "duration": 7.0,
      "illustrative": true,
      "background": {
        "type": "gradient",
        "gradient": {"from": "#080E1E", "to": "#17233D", "direction": "diagonal"}
      },
      "elements": [
        {"id": "calc_title", "type": "text", "text": "Annual Income Replacement Rule", "position": "top_center", "style": "heading", "layer": 4},
        {"id": "calc_icon", "type": "icon", "asset": "calculator_01", "position": "center_left", "width": 200, "height": 200, "layer": 2},
        {"id": "income_metric", "type": "metric", "value": 1000000, "prefix": "₹", "label": "Annual Household Income", "sublabel": "10 Lakh Baseline", "format": "lakh", "position": "top_right", "layer": 3},
        {"id": "cover_metric", "type": "metric", "value": 10000000, "prefix": "₹", "label": "Recommended Life Cover", "sublabel": "10x Income Multiple", "format": "crore", "position": "center_right", "layer": 3},
        {"id": "calc_callout", "type": "callout", "text": "Rule of Thumb: Minimum 10 times annual income for complete family security.", "variant": "success", "position": "bottom_center", "layer": 4}
      ],
      "animations": [
        {"target": "calc_title", "action": "fadeIn", "start": 0.0, "duration": 0.6},
        {"target": "calc_icon", "action": "fadeIn", "start": 0.3, "duration": 0.6},
        {"target": "income_metric", "action": "counter", "start": 0.8, "duration": 1.5, "from": 0, "to": 1000000},
        {"target": "cover_metric", "action": "counter", "start": 2.4, "duration": 1.8, "from": 0, "to": 10000000},
        {"target": "calc_callout", "action": "fadeIn", "start": 3.8, "duration": 0.8}
      ],
      "visual_cues": ["calc_title", "calc_icon", "income_metric", "cover_metric", "calc_callout"]
    }
  ]
}
</one_shot_example>"""

    prompt = (
        f"Course: {video['course_title']}\nModule: {video['module_title']}\nVideo: {video['title']}\n"
        f"{track_instruction}\n"
        f"Keywords to teach: {', '.join(video['keywords'])}\nKey points: {' | '.join(video.get('key_points') or [])}\n"
        f"Target length: {video['target_seconds']} seconds (about {words} spoken words in total).\n\n{context}\n\n"
        f"<catalogue>\n{catalogue_brief(cat)}\n</catalogue>\n\n"
        f"{one_shot}\n\n"
        + (f"<feedback>{feedback}</feedback>\n\n" if feedback else "")
        + f"Write the video as about {count} scenes. Rules:\n"
        f"- Length: each scene's narration is about {per_scene} words (two full sentences), about {words} words "
        f"in total and never under {least}. Scene length comes from the narration, so short narration makes the "
        "video too short to use.\n"
        "- Narration is spoken by an Indian English narrator to sales staff: plain, warm, one idea per scene. "
        "Use only facts and figures from the passages.\n"
        "- A worked example with made-up amounts is allowed only if the narration says it is an example "
        "(\"Let's take a simple example...\", \"Suppose...\"); mark that scene \"illustrative\": true.\n"
        "- Every keyword is said in the narration and shown on screen (a text element or a metric label).\n"
        "- Elements: Use only catalogue assets, element types, positions and styles. A metric shows a number the "
        "narration says in the same scene; give its value as a plain number (1000000 for ten lakh).\n"
        "- SPATIAL LAYOUT & SCREEN BOUNDARIES (STRICT):\n"
        "  * Every scene should have 3 to 6 distinct pedagogical elements filling the canvas gracefully.\n"
        "  * 'top_center': Scene title or heading (style: 'heading' or 'title', layer: 4).\n"
        "  * 'center_left': Main focal graphic, illustration, or icon (layer: 2).\n"
        "  * 'top_right' / 'center_right': Supporting metric cards (with label & sublabel), checklist cards, or info cards (layer: 3).\n"
        "  * 'bottom_center': Key takeaway callout (variant: 'info'|'warning'|'success'|'danger') or formula (layer: 4).\n"
        "  * AVATAR ZONE: Keep 'bottom_right' strictly CLEAR and vacant. The presenter avatar stands in bottom_right. Do not place elements there.\n"
        "  * NO OVERLAPS: Do NOT place multiple elements in the same position in any scene.\n"
        "- Animations use only catalogue actions; 'start' and 'duration' are seconds from the start of the scene, "
        "inside the scene's 'duration'. Elements appear with staggered entries when mentioned.\n"
        "- visual_cues are the ids of the elements on screen while the scene is narrated.\n\n"
        'Return {"scenes": [{"purpose": str (snake_case), "narration": str, "duration": number, "illustrative"?: bool, '
        '"background"?: {"type": "gradient", "gradient": {"from": str, "to": str, "direction": str}}, '
        '"elements": [{"id": str, "type": str, "asset"?: str, "icon"?: str, "text"?: str, "value"?: number, "prefix"?: str, '
        '"suffix"?: str, "label"?: str, "sublabel"?: str, "variant"?: str, "format"?: str, "position": str, "style"?: str, "layer"?: int, "width"?: int, "height"?: int}], '
        '"animations": [{"target": str, "action": str, "start": number, "duration": number, "from"?: any, "to"?: any}], '
        '"visual_cues": [str]}]}'
    )
    data = await agent_llm.complete_json("script", SYSTEM, prompt)
    scenes = data.get("scenes") if isinstance(data, dict) else data
    if not isinstance(scenes, list) or not scenes or not all(isinstance(s, dict) for s in scenes):
        raise LLMUnavailable("The script model did not return a list of scenes")
    return scenes


# ── Template script agent (offline) ──────────────────────────────────────────
def _clean_point(text: str) -> str:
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
    budget = max(45.0, video["target_seconds"] * settings.words_per_second - 40)  # intro + recap take about 40 words
    chosen, used = [], 0
    for p in points:
        if chosen and used + len(p.split()) > budget:
            break
        chosen.append(p)
        used += len(p.split())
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
        "narration": f"In this video we look at {title.replace(' — ', ': ')}.{covers}",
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

        # Bottom callout: either diagnostic clarification for remedial, or takeaway for regular
        callout_text = f"Exam Tip: Understand how {keyword.lower()} affects customer benefits." if is_remedial else f"Key Feature: {keyword[:1].upper()}{keyword[1:]} is essential when discussing coverage."
        callout_el = {"id": f"callout_{i}", "type": "callout", "text": callout_text,
                      "variant": "warning" if is_remedial else "info", "position": "bottom_center", "layer": 4}
        elements.append(callout_el)
        anims.append({"target": callout_el["id"], "action": "fadeIn", "start": 1.5, "duration": 0.6})
        cues.append(callout_el["id"])

        scenes.append({
            "purpose": "explain_" + slug(keyword),
            "duration": None,
            "background": {"type": "gradient", "gradient": {"from": "#080E1E", "to": "#17233D", "direction": "diagonal"}},
            "narration": point,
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
        "narration": f"To recap, remember {spoken}. Explain each one to the customer using the brochure's own terms.",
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
