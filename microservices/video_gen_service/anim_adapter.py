"""Renders our video.json with the vector animation engine (vector-anim-engine/, Remotion).

The engine is the renderer for now: it draws a project JSON close to our video.json. This
module converts one into the other and runs the engine's CLI:

    video.json (Sample_video.json format)  ->  engine project (its Zod schema)  ->  MP4

What the conversion does:
  - assets: our {logical name: asset id} becomes the engine's registry {asset id: definition};
    illustrations point at the asset id; our person/child assets map to the engine's family figures
  - positions 'left' / 'right' become 'center_left' / 'center_right'; text style 'heading' becomes
    'title' ('subtitle' when longer than the engine's 60-character title limit)
  - every element gets a layer (illustration 2, metric 3, text 4); 'group' elements, which the
    engine does not draw, are dropped with the animations that target them
  - animations get easings and stay inside their scene; scenes get a background and a short fade
  - the narration is shown as a caption at the bottom of each scene: the MP4 has no voice until the
    TTS step exists, so the caption carries what the narrator will say"""
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import stopping
from .config import settings

# The engine's built-in registry (vector-anim-engine/src/assets/registry)
ENGINE_ASSETS: Dict[str, Dict[str, str]] = {
    "family_01": {"type": "illustration", "category": "customer"},
    "advisor_01": {"type": "illustration", "category": "sales_advisor"},
    "family_father": {"type": "illustration", "category": "customer"},
    "family_mother": {"type": "illustration", "category": "customer"},
    "family_child": {"type": "illustration", "category": "customer"},
    "shield_01": {"type": "icon", "category": "protection"},
    "money_01": {"type": "icon", "category": "financial"},
    "house_01": {"type": "icon", "category": "property"},
    "hospital_01": {"type": "icon", "category": "health"},
    "calendar_01": {"type": "icon", "category": "generic"},
    "education_01": {"type": "icon", "category": "education"},
    "retirement_01": {"type": "icon", "category": "generic"},
    "document_01": {"type": "icon", "category": "generic"},
    "car_01": {"type": "icon", "category": "property"},
    "risk_01": {"type": "icon", "category": "generic"},
    "calculator_01": {"type": "icon", "category": "financial"},
    "chart_01": {"type": "icon", "category": "financial"},
    "heart_01": {"type": "icon", "category": "health"},
    "umbrella_01": {"type": "icon", "category": "protection"},
    "coin_01": {"type": "icon", "category": "financial"},
    "growth_01": {"type": "icon", "category": "financial"},
    "lightbulb_01": {"type": "icon", "category": "generic"},
    "target_01": {"type": "icon", "category": "generic"},
    "handshake_01": {"type": "icon", "category": "generic"},
    "clock_01": {"type": "icon", "category": "generic"},
    "piggybank_01": {"type": "icon", "category": "financial"},
    "trophy_01": {"type": "icon", "category": "generic"},
    "checklist_01": {"type": "icon", "category": "generic"},
    "graph_up_01": {"type": "icon", "category": "financial"},
    "lock_01": {"type": "icon", "category": "protection"},
    "star_01": {"type": "icon", "category": "generic"},
}
ASSET_ALIASES = {
    "person_male_01": "family_father",
    "person_female_01": "family_mother",
    "child_01": "family_child",
    "bulb_01": "lightbulb_01",
    "idea_01": "lightbulb_01",
    "goal_01": "target_01",
    "deal_01": "handshake_01",
    "time_01": "clock_01",
    "savings_01": "piggybank_01",
    "award_01": "trophy_01",
    "secure_01": "lock_01",
    "rating_01": "star_01",
}
POSITIONS = {"left": "center_left", "right": "center_right"}
CLEAR_OF = {"bottom_right": "center_right", "bottom_left": "center_left"}  # where a corner's elements go instead
FADE = 0.4  # seconds of cross-fade between scenes
# Where a lifted bottom callout is centred, as a share of the height: its lower edge stays above the
# two-line caption box (about the bottom 17% of the frame)
LIFTED_BOTTOM_Y = 0.70
ENGINE_POSITIONS = {"top", "top_left", "top_center", "top_right", "center_left", "center", "center_right",
                    "bottom_left", "bottom_center", "bottom_right"}
TEXT_STYLES = {"title", "subtitle", "body", "caption", "label", "highlight"}
LAYERS = {"illustration": 2, "metric": 3, "text": 4}
EASING = {"fadeIn": "easeOut", "fadeOut": "easeIn", "move": "easeInOut", "scale": "spring", "counter": "easeOut",
          "pulse": "easeInOut", "highlight": "easeInOut"}


# The engine's validator rejects the whole project over one long text (vector-anim-engine validator: TEXT_LIMIT)
TEXT_LIMITS = {"title": 60, "subtitle": 120, "body": 300, "callout": 200}


def _fit(text: str, limit: int) -> str:
    """The text cut at a word boundary to at most `limit` characters, with an ellipsis when cut."""
    if len(text) <= limit:
        return text
    return text[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def _position(value: Any) -> str:
    """Map a script position to one the engine supports ('center' if unknown)."""
    pos = POSITIONS.get(value, value) if isinstance(value, str) else "center"
    return pos if pos in ENGINE_POSITIONS else "center"


def _element(e: Dict[str, Any], assets: Dict[str, str], used: Dict[str, Dict[str, str]]) -> Optional[Dict[str, Any]]:
    """Translate one script element into the engine's element format. None if it cannot be drawn."""
    kind = e.get("type")
    out: Dict[str, Any] = {"id": e["id"], "position": _position(e.get("position", "center")), "layer": LAYERS.get(kind, 3)}
    if kind == "illustration":
        asset = assets.get(e.get("asset", ""), e.get("asset", ""))
        asset = ASSET_ALIASES.get(asset, asset)
        definition = ENGINE_ASSETS.get(asset, {"type": "illustration", "category": "generic"})
        used[asset] = {**definition, "version": "1.0"}
        ill = {**out, "type": "illustration", "asset": asset}
        if "width" in e:
            ill["width"] = e["width"]
        if "height" in e:
            ill["height"] = e["height"]
        return ill
    if kind == "metric":
        metric = {**out, "type": "metric", "value": e["value"], "label": e.get("label") or ""}
        for key in ("prefix", "suffix", "sublabel", "format"):
            if e.get(key):
                metric[key] = e[key]
        return metric
    if kind == "text":
        style = "title" if e.get("style") == "heading" else e.get("style") if e.get("style") in TEXT_STYLES else "body"
        text = str(e.get("text") or "")
        if style == "title" and len(text) > TEXT_LIMITS["title"]:
            style = "subtitle"
        return {**out, "type": "text", "text": _fit(text, TEXT_LIMITS.get(style, 300)), "style": style}
    if kind == "icon":
        icon = assets.get(e.get("icon", ""), e.get("icon", ""))
        icon = ASSET_ALIASES.get(icon, icon)
        definition = ENGINE_ASSETS.get(icon, {"type": "icon", "category": "generic"})
        used[icon] = {**definition, "version": "1.0"}
        res = {**out, "type": "icon", "icon": icon}
        if "size" in e:
            res["size"] = e["size"]
        if "color" in e:
            res["color"] = e["color"]
        return res
    if kind in ("callout", "question", "timeline", "process", "calculation", "comparison", "chart", "progressBar", "shape", "customer", "policy", "shield", "money", "financialGap"):
        # Pass through full rich pedagogical element
        res = dict(e)
        if kind == "callout" and isinstance(res.get("text"), str):
            res["text"] = _fit(res["text"], TEXT_LIMITS["callout"])  # a longer callout fails the whole render
        res["position"] = _position(e.get("position", "center"))
        res["layer"] = e.get("layer", LAYERS.get(kind, 3))
        return res
    return None  # 'group' and anything else the engine does not draw


def to_engine_project(video: Dict[str, Any], captions: bool = True, align_transitions: bool = False,
                      keep_clear: str = "", lift_bottom: bool = False) -> Dict[str, Any]:
    """Our video.json as a project the vector animation engine renders.

    The engine starts each scene a fade early (scene k at sum(durations) - k * fade), which slowly
    pulls the picture ahead of a narration track. align_transitions lengthens every faded scene by
    its fade, so scene k starts exactly where video.json puts it; the extra tail at the end is cut
    off when the narration is added. keep_clear moves elements out of one corner (the presenter's).
    lift_bottom raises 'bottom_center' elements so they stay clear of captions burned in afterwards
    (captions.py), which sit along the bottom edge."""
    assets_used: Dict[str, Dict[str, str]] = {}
    narration = {s["id"]: s for s in video["narration"]["segments"]}
    segments = list(video["narration"]["segments"])
    scenes: List[Dict[str, Any]] = []
    for k, scene in enumerate(video["scenes"]):
        duration = float(scene["duration"])
        elements = [e for e in (_element(x, video.get("assets", {}), assets_used) for x in scene["elements"]) if e]
        for e in elements:
            if keep_clear and e["position"] == keep_clear:
                e["position"] = CLEAR_OF.get(keep_clear, "center")
            if lift_bottom and e["position"] == "bottom_center":
                w, h = video["project"]["width"], video["project"]["height"]
                e["position"] = {"x": round(w / 2), "y": round(h * LIFTED_BOTTOM_Y)}
        ids = {e["id"] for e in elements}
        animations = []
        for a in scene.get("animations", []):
            if a["target"] not in ids:
                continue
            start = min(float(a["start"]), max(0.0, duration - 0.2))
            anim = {"target": a["target"], "action": a["action"], "start": round(start, 3),
                    "duration": round(max(0.1, min(float(a["duration"]), duration - start)), 3),
                    "easing": EASING.get(a["action"], "easeOut")}
            if a["action"] == "move":
                anim["to"] = _position(a.get("to"))
            elif a["action"] in ("scale", "counter"):
                anim["to"] = float(a["to"]) if a.get("to") is not None else 1.0
                if a.get("from") is not None:
                    anim["from"] = float(a["from"])
            animations.append(anim)
        segment = segments[k] if k < len(segments) else None
        if captions and segment and "caption" not in ids:
            elements.append({"id": "caption", "type": "text", "text": segment["text"][:300], "style": "caption",
                             "position": "bottom_center", "layer": 4, "width": 1600, "height": 150})
            animations.append({"target": "caption", "action": "fadeIn", "start": 0, "duration": 0.4, "easing": "easeOut"})
        bg = scene.get("background", {"type": "solid"})
        engine_scene = {"id": scene["id"], "duration": duration, "background": bg,
                        "elements": elements, "animations": animations}
        if k < len(video["scenes"]) - 1:
            engine_scene["transition"] = scene.get("transition", {"type": "fade", "duration": FADE})
            if align_transitions:
                engine_scene["duration"] = round(duration + FADE, 3)
        scenes.append(engine_scene)
    project = video["project"]
    return {
        "version": "1.0",
        "project": {"id": project["id"], "title": project["title"], "duration": project["duration"],
                    "width": project["width"], "height": project["height"], "fps": project["fps"],
                    "description": "Rendered from the script engine's video.json"},
        "theme": {"name": video.get("theme", {}).get("name", "insurance_professional")},
        "assets": dict(sorted(assets_used.items())),
        "narration": {"segments": [{k2: s[k2] for k2 in ("id", "text", "start", "duration")} for s in narration.values()]},
        "scenes": scenes,
    }


class RenderFailed(Exception):
    """Raised when the animation engine fails to render a video."""
    pass


def engine_dir() -> Path:
    """The folder of the vector animation engine."""
    return Path(settings.anim_engine_dir)


def _find_npx() -> Optional[str]:
    """Find npx on PATH or in the usual Node.js install folders. None if Node.js is missing."""
    on_path = shutil.which("npx")
    if on_path:
        return on_path
    for candidate in [r"C:\Program Files\nodejs\npx.cmd", r"C:\Program Files\nodejs\npx"]:
        if os.path.isfile(candidate):
            return candidate
    return None


def available() -> bool:
    """The engine is on disk with its node_modules installed, and node/npx are on PATH."""
    root = engine_dir()
    return (root / "scripts" / "render.ts").is_file() and (root / "node_modules" / "remotion").is_dir() \
        and _find_npx() is not None


def render(video: Dict[str, Any], out_mp4: Path, keep_project: Optional[Path] = None, timeout: float = 1800, #SAM
           align_transitions: bool = False, keep_clear: str = "", captions: bool = True,
           lift_bottom: bool = False) -> Path:
    """Render a video.json to an MP4 with the engine. Writes the engine project next to the MP4 when asked."""
    npx = _find_npx()
    if not available() or not npx:
        raise RenderFailed(f"vector-anim-engine is not installed at {engine_dir()} (run npm install there)")
    project = to_engine_project(video, captions=captions, align_transitions=align_transitions, keep_clear=keep_clear,
                                lift_bottom=lift_bottom)
    out_mp4 = Path(out_mp4).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="anim_") as tmp:
        project_file = Path(tmp) / f"{project['project']['id']}.json"
        project_file.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
        if keep_project:
            Path(keep_project).write_text(json.dumps(project, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        node_dir = r"C:\Program Files\nodejs"
        path_var = f"{node_dir};{os.environ.get('PATH', '')}" if os.path.isdir(node_dir) else os.environ.get('PATH', '')
        env = {**os.environ, "PATH": path_var, "TS_NODE_TRANSPILE_ONLY": "true"}  # the engine is not type-check clean
        # FUTURE: every render starts Node, ts-node and a fresh Remotion bundle (about a minute of the 3-4).
        # A long-running render server that bundles once (Remotion's renderMedia API), or Remotion Lambda
        # for parallel cloud renders, would cut that. node_dir above is a Windows-only path.
        # stopping.run: the admin's Stop button kills the engine (and its Chrome) within a second
        done = stopping.run([npx, "ts-node", "scripts/render.ts", str(project_file), f"--out={out_mp4}"],
                            cwd=str(engine_dir()), env=env, text=True,
                            encoding="utf-8", errors="replace", timeout=timeout)
        if done.returncode != 0 or not out_mp4.is_file():
            tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-8:])
            raise RenderFailed(f"the engine could not render {project['project']['id']}: {tail[:1500]}")
    return out_mp4
