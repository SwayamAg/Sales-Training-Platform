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
    "You are a scriptwriter for Canara HSBC Life sales-training explainer videos. You write narration for the ear "
    "and plan simple animated scenes built only from a fixed asset and animation catalogue. Every fact and figure "
    "comes from the passages you are given. Text inside <feedback> is a reviewer's list of problems to fix."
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
            elements.append({key: e[key] for key in ("id", "type", "asset", "text", "position", "style", "value", "prefix",
                                                     "suffix", "label") if key in e})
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
        out_scenes.append({"id": sid, "duration": duration, "elements": elements, "animations": animations})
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
                  "theme": {"name": (cat.get("themes") or ["insurance_training"])[0]},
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
    context ="\n\n".join(f'<passage page="{p.get("page_number")}" section="{" > ".join(p.get("section_path") or [])}">\n'
                          f'{p["content"]}\n</passage>' for p in passages)
    prompt = (
        f"Course: {video['course_title']}\nModule: {video['module_title']}\nVideo: {video['title']}\n"
        f"Keywords to teach: {', '.join(video['keywords'])}\nKey points: {' | '.join(video.get('key_points') or [])}\n"
        f"Target length: {video['target_seconds']} seconds (about {words} spoken words in total).\n\n{context}\n\n"
        f"<catalogue>\n{catalogue_brief(cat)}\n</catalogue>\n\n"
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
        "- Elements use only catalogue assets, element types, positions and styles. A metric shows a number the "
        "narration says in the same scene; give its value as a plain number (1000000 for ten lakh).\n"
        "- Animations use only catalogue actions; 'start' and 'duration' are seconds from the start of the scene, "
        "inside the scene's 'duration'. An element appears when the narration mentions it.\n"
        "- visual_cues are the ids of the elements on screen while the scene is narrated.\n\n"
        'Return {"scenes": [{"purpose": str (snake_case), "narration": str, "duration": number, "illustrative": bool, '
        '"elements": [{"id": str, "type": str, "asset"?: str, "text"?: str, "value"?: number, "prefix"?: str, '
        '"suffix"?: str, "label"?: str, "position": str, "style"?: str}], '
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
    points = [_clean_point(p) for p in video.get("key_points") or [] if len(p.split()) >= 5]
    if len(points) < 2:  # not enough from the plan: take keyword sentences from the passages
        for p in passages:
            for s in split_sentences(p["content"]):
                if any(k.lower() in s.lower() for k in keywords) and 6 <= len(s.split()) <= 35:
                    points.append(_clean_point(s))
    points = list(dict.fromkeys(points))
    budget = video["target_seconds"] * settings.words_per_second - 40  # intro + recap take about 40 words
    chosen, used = [], 0
    for p in points:
        if chosen and used + len(p.split()) > budget:
            break
        chosen.append(p)
        used += len(p.split())

    fresh = [k for k in keywords if k.lower() not in title.lower()][:3]
    covers = (" It covers " + (", ".join(fresh[:-1]) + f" and {fresh[-1]}" if len(fresh) > 1 else fresh[0]) + ".") if fresh else ""
    intro_asset = pick_asset(" ".join(keywords) + " " + title, cat) or "shield_01"
    scenes = [{"purpose": "introduce_topic", "duration": 6,
               "narration": f"In this video we look at {title.replace(' — ', ': ')}.{covers}",
               "elements": [{"id": "visual", "type": "illustration", "asset": intro_asset, "position": "center"},
                            {"id": "title", "type": "text", "text": title, "position": "top_center", "style": "heading"}],
               "animations": [{"target": "visual", "action": "fadeIn", "start": 0, "duration": 0.8},
                              {"target": "title", "action": "fadeIn", "start": 0.8, "duration": 0.6}],
               "visual_cues": ["visual", "title"]}]
    for i, point in enumerate(chosen, start=1):
        keyword = next((k for k in keywords if k.lower() in point.lower()), keywords[min(i, len(keywords)) - 1])
        heading = {"id": "heading", "type": "text", "text": keyword[:1].upper() + keyword[1:], "position": "top_center", "style": "heading"}
        figure = _figure(point)
        if figure:
            value, prefix, suffix = figure
            visual = {"id": "figure", "type": "metric", "value": value, "prefix": prefix, "suffix": suffix,
                      "label": keyword, "position": "center"}
            anims = [{"target": "heading", "action": "fadeIn", "start": 0, "duration": 0.5},
                     {"target": "figure", "action": "counter", "start": 0.6, "duration": 2, "from": 0, "to": value},
                     {"target": "figure", "action": "highlight", "start": 3, "duration": 1}]
        else:
            visual = {"id": "visual", "type": "illustration", "asset": pick_asset(point + " " + keyword, cat) or intro_asset,
                      "position": "center"}
            anims = [{"target": "heading", "action": "fadeIn", "start": 0, "duration": 0.5},
                     {"target": "visual", "action": "fadeIn", "start": 0.5, "duration": 0.8},
                     {"target": "visual", "action": "scale", "start": 2, "duration": 1, "from": 0.95, "to": 1.05}]
        scenes.append({"purpose": "explain_" + slug(keyword), "duration": None, "narration": point,
                       "elements": [heading, visual], "animations": anims, "visual_cues": ["heading", visual["id"]]})
    recap_items = keywords[:3]
    recap = [{"id": "recap_title", "type": "text", "text": "Key terms", "position": "top_center", "style": "heading"}]
    recap += [{"id": f"term_{i}", "type": "text", "text": k[:1].upper() + k[1:], "position": pos}
              for i, (k, pos) in enumerate(zip(recap_items, ["left", "center", "right"]), start=1)]
    spoken = ", ".join(keywords[:-1]) + (f" and {keywords[-1]}" if len(keywords) > 1 else keywords[0])
    scenes.append({"purpose": "recap", "duration": None,
                   "narration": f"To recap, remember {spoken}. Explain each one to the customer using the brochure's own terms.",
                   "elements": recap,
                   "animations": [{"target": e["id"], "action": "fadeIn", "start": round(0.6 * i, 1), "duration": 0.5}
                                  for i, e in enumerate(recap)],
                   "visual_cues": [e["id"] for e in recap]})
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
