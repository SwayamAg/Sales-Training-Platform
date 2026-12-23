"""Step 3b: checks a video.json + audio.json pair against the contracts, the renderer's
catalogue and the rules that keep the two files in sync (Video_Gen.md, "Current scope").

Every problem is an issue the script agent can act on:
    {severity: blocker|major|minor, stage: "script", rule, where, problem, fix_hint}
Blockers make the files unusable for the renderer; majors should be fixed; minors are notes."""
from typing import Any, Dict, List, Optional

from pydantic import ValidationError

from .config import settings
from .contracts import AudioScript, VideoSpec, catalogue as load_catalogue
from .numbers import values_in

TIME_TOL = 0.05  # seconds of rounding slack when comparing times


def issue(severity: str, rule: str, where: str, problem: str, fix_hint: str = "", stage: str = "script") -> Dict[str, Any]:
    """One problem found in a script, with how serious it is and how to fix it."""
    return {"severity": severity, "stage": stage, "rule": rule, "where": where, "problem": problem, "fix_hint": fix_hint}


def num(x: Any) -> str:
    """A number for a message: 1000000 -> '1000000', 0.5 -> '0.5' (never '1e+06')."""
    x = float(x)
    return f"{x:.0f}" if x == int(x) else f"{x:g}"


def words(text: str) -> int:
    """The number of words in a text."""
    return len((text or "").split())


def _schema_issues(name: str, exc: ValidationError) -> List[Dict[str, Any]]:
    """Turn schema validation errors into blocker issues (at most 20)."""
    return [issue("blocker", "schema", f"{name}:" + ".".join(str(p) for p in e["loc"]), e["msg"],
                  "Follow the contract exactly; no extra or missing fields.") for e in exc.errors()[:20]]


def validate(video: Dict[str, Any], audio: Dict[str, Any], cat: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """All rule violations in the pair (an empty list means both files are valid and in sync)."""
    cat = cat or load_catalogue()
    found: List[Dict[str, Any]] = []
    try:
        v = VideoSpec.model_validate(video)
    except ValidationError as exc:
        found += _schema_issues("video.json", exc)
        v = None
    try:
        a = AudioScript.model_validate(audio)
    except ValidationError as exc:
        found += _schema_issues("audio.json", exc)
        a = None
    if v:
        found += _video_rules(v, cat)
    if a:
        found += _audio_rules(a, cat)
    if v and a:
        found += _sync_rules(v, a, cat)
    return found


def _video_rules(v: VideoSpec, cat: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Check video.json against the engine's rules: format, length, elements and animations."""
    out: List[Dict[str, Any]] = []
    p = v.project
    expected = cat.get("video", {})
    if (p.width, p.height, p.fps) != (expected.get("width", p.width), expected.get("height", p.height), expected.get("fps", p.fps)):
        out.append(issue("minor", "format", "project", f"{p.width}x{p.height}@{p.fps} differs from the renderer's "
                         f"{expected.get('width')}x{expected.get('height')}@{expected.get('fps')}."))
    if not 30 <= p.duration <= 120:
        out.append(issue("major", "duration", "project.duration", f"{p.duration:g} s is outside 30-120 s.",
                         f"Scene length comes from the narration at {settings.words_per_second:g} words/s: write "
                         f"{'more' if p.duration < 30 else 'fewer'} words or scenes so the narration totals "
                         f"{int(30 * settings.words_per_second)}-{int(120 * settings.words_per_second)} words."))
    if v.theme.name not in cat.get("themes", []):
        out.append(issue("blocker", "catalogue", "theme", f"Theme '{v.theme.name}' is not in the catalogue.",
                         f"Use one of: {', '.join(cat.get('themes', []))}."))
    for logical, asset_id in v.assets.items():
        if asset_id not in cat.get("assets", {}):
            out.append(issue("blocker", "catalogue", f"assets.{logical}", f"Asset '{asset_id}' is not in the catalogue.",
                             "Use only catalogue assets."))

    # the timeline: narration segments tile 0 -> duration with no gaps
    clock = 0.0
    for seg in v.narration.segments:
        if abs(seg.start - clock) > TIME_TOL:
            out.append(issue("blocker", "timeline", f"narration.{seg.id}", f"starts at {seg.start:g} s; expected {clock:g} s.",
                             "Segments must follow each other with no gap or overlap."))
        clock = seg.start + seg.duration
    if abs(clock - p.duration) > 0.1:
        out.append(issue("blocker", "timeline", "narration", f"segments end at {clock:g} s but the video lasts {p.duration:g} s."))
    total = sum(s.duration for s in v.scenes)
    if abs(total - p.duration) > 0.1:
        out.append(issue("blocker", "timeline", "scenes", f"scene durations add up to {total:g} s, not {p.duration:g} s."))

    seen_scenes = set()
    for scene in v.scenes:
        where = scene.id
        if scene.id in seen_scenes:
            out.append(issue("blocker", "ids", where, "Duplicate scene id."))
        seen_scenes.add(scene.id)
        ids = [e.id for e in scene.elements]
        if len(ids) != len(set(ids)):
            out.append(issue("blocker", "ids", where, "Duplicate element ids in the scene."))
        elements = {e.id: e for e in scene.elements}
        for e in scene.elements:
            ew = f"{where}.{e.id}"
            if e.type == "illustration":
                if not e.asset:
                    out.append(issue("blocker", "element", ew, "An illustration needs an asset."))
                elif e.asset not in v.assets:
                    out.append(issue("blocker", "element", ew, f"Asset '{e.asset}' is not declared in project assets."))
            if e.type == "text" and not (e.text or "").strip():
                out.append(issue("blocker", "element", ew, "A text element needs text."))
            if e.type == "metric" and e.value is None:
                out.append(issue("blocker", "element", ew, "A metric needs a value."))
            if e.position and e.position not in cat.get("positions", []):
                out.append(issue("major", "catalogue", ew, f"Position '{e.position}' is not in the catalogue."))
            if e.style and e.style not in cat.get("styles", []):
                out.append(issue("major", "catalogue", ew, f"Style '{e.style}' is not in the catalogue."))
        actions = cat.get("actions", {})
        for i, anim in enumerate(scene.animations):
            aw = f"{where}.animations[{i}]"
            if anim.target not in elements:
                out.append(issue("blocker", "animation", aw, f"Target '{anim.target}' is not an element of {scene.id}."))
            if anim.action not in actions:
                out.append(issue("blocker", "catalogue", aw, f"Action '{anim.action}' is not in the catalogue.",
                                 f"Use one of: {', '.join(actions)}."))
            else:
                missing = [k for k in actions[anim.action] if getattr(anim, "from_" if k == "from" else k) is None]
                if missing:
                    out.append(issue("major", "animation", aw, f"'{anim.action}' needs {', '.join(missing)}."))
            if anim.start + anim.duration > scene.duration + TIME_TOL:
                out.append(issue("blocker", "animation", aw, f"ends at {anim.start + anim.duration:g} s, after the scene's "
                                 f"{scene.duration:g} s.", "Keep every animation inside its scene."))
            target = elements.get(anim.target)
            if anim.action == "counter" and target is not None and target.type == "metric" and \
                    anim.to is not None and isinstance(anim.to, (int, float)) and abs(float(anim.to) - (target.value or 0)) > 0.5:
                out.append(issue("blocker", "numbers", aw, f"counter ends at {num(anim.to)} but the metric shows {num(target.value)}."))
    return out


def _audio_rules(a: AudioScript, cat: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Check audio.json against the allowed audiences, languages, voices and pacing."""
    out: List[Dict[str, Any]] = []
    spec = cat.get("audio", {})
    lesson, voice = a.lesson, a.narration.voice
    for value, allowed, where in ((lesson.audience, spec.get("audiences"), "lesson.audience"),
                                  (lesson.language, spec.get("languages"), "lesson.language"),
                                  (voice.style, spec.get("styles"), "narration.voice.style"),
                                  (voice.tone, spec.get("tones"), "narration.voice.tone"),
                                  (voice.pace, list(spec.get("paces", {})), "narration.voice.pace")):
        if allowed and value not in allowed:
            out.append(issue("major", "catalogue", where, f"'{value}' is not one of {', '.join(allowed)}."))
    total = sum(s.estimated_duration for s in a.narration.segments)
    if abs(total - a.narration.total_estimated_duration) > 0.1:
        out.append(issue("minor", "durations", "narration.total_estimated_duration",
                         f"is {a.narration.total_estimated_duration:g} s but the segments add up to {total:g} s."))
    if abs(total - lesson.target_duration) > 0.05 * lesson.target_duration:
        out.append(issue("major", "durations", "narration", f"segments add up to {total:g} s, more than 5% off the "
                         f"target {lesson.target_duration:g} s."))
    low, high = spec.get("paces", {}).get(voice.pace, [0, 99])
    for s in a.narration.segments:
        rate = words(s.text) / s.estimated_duration
        if rate > high:
            out.append(issue("major", "pace", f"audio.{s.id}", f"{words(s.text)} words in {s.estimated_duration:g} s "
                             f"({rate:.1f} words/s) is too fast for a '{voice.pace}' pace (max {high}).",
                             "Shorten the narration or give the scene more time."))
        elif rate < low:
            out.append(issue("minor", "pace", f"audio.{s.id}", f"{rate:.1f} words/s leaves long silences (min {low})."))
    return out


def _sync_rules(v: VideoSpec, a: AudioScript, cat: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Check that video.json and audio.json describe the same lesson, scene for scene."""
    out: List[Dict[str, Any]] = []
    if v.project.id != a.lesson.id:
        out.append(issue("blocker", "sync", "id", f"video.json id '{v.project.id}' differs from audio.json '{a.lesson.id}'."))
    if v.project.title != a.lesson.title:
        out.append(issue("major", "sync", "title", "The two files have different titles."))
    if abs(v.project.duration - a.lesson.target_duration) > TIME_TOL:
        out.append(issue("blocker", "sync", "duration", f"video lasts {v.project.duration:g} s but audio targets "
                         f"{a.lesson.target_duration:g} s."))
    vsegs, asegs, scenes = v.narration.segments, a.narration.segments, v.scenes
    if not (len(vsegs) == len(asegs) == len(scenes)):
        out.append(issue("blocker", "sync", "segments", f"{len(scenes)} scenes, {len(vsegs)} video narration segments and "
                         f"{len(asegs)} audio segments: they must pair one to one."))
    scene_ids = {s.id for s in scenes}
    for k, (scene, vs, au) in enumerate(zip(scenes, vsegs, asegs)):
        where = f"{scene.id}/{vs.id}"
        if vs.id != au.id:
            out.append(issue("blocker", "sync", where, f"video segment '{vs.id}' pairs with audio segment '{au.id}'."))
        if au.scene_id not in scene_ids:
            out.append(issue("blocker", "sync", where, f"audio scene_id '{au.scene_id}' is not a scene."))
        elif au.scene_id != scene.id:
            out.append(issue("blocker", "sync", where, f"audio segment {au.id} points at {au.scene_id}, not {scene.id}."))
        if abs(scene.duration - vs.duration) > TIME_TOL:
            out.append(issue("blocker", "sync", where, f"scene lasts {scene.duration:g} s but its narration segment "
                             f"{vs.duration:g} s."))
        if " ".join(vs.text.split()) != " ".join(au.text.split()):
            out.append(issue("blocker", "sync", where, "The narration text differs between video.json and audio.json.",
                             "Write the narration once and use the same text in both files."))
        if abs(au.estimated_duration - scene.duration) > 0.1 * scene.duration:
            out.append(issue("major", "sync", where, f"estimated {au.estimated_duration:g} s vs scene {scene.duration:g} s "
                             "(more than 10% apart)."))
        element_ids = {e.id for e in scene.elements}
        stray = [c for c in au.visual_cues if c not in element_ids]
        if stray:
            out.append(issue("major", "sync", where, f"visual cues {stray} are not element ids of {scene.id}.",
                             "Each visual cue names an element in the scene, so the renderer knows what it means."))
        said = values_in(au.text)
        for e in scene.elements:
            if e.type == "metric" and e.value is not None and round(float(e.value), 4) not in said:
                out.append(issue("major", "numbers", f"{where}.{e.id}", f"The metric shows {num(e.value)} but the narration "
                                 "does not say that number.", "Say the figure the scene shows, in words."))
    return out


def blockers(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Only the blocker issues."""
    return [i for i in issues if i["severity"] == "blocker"]
