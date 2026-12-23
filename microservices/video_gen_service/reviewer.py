"""Step 7: the reviewer agent. In the scripts-only scope it runs two gates:

7A script gate  - one video's video.json + audio.json, after the validator
7D course check - the whole course once every video has a verdict

Each gate runs cheap automatic checks first (the validator, grounding of every figure in the
document, compliance phrases, keyword coverage) and then, if they leave no blocker, an LLM
judge using the reviewer role's model. The verdict says what to re-run:
    {gate, round, passed, scores, issues[], judge, retrigger: {from_stage, scenes|modules} | None}"""
import re
from typing import Any, Dict, List, Optional

from ..grounding.llm import LLMUnavailable
from . import agent_llm
from .config import settings
from .numbers import figures_in
from .validator import blockers, issue, num, validate

COMPLIANCE_PHRASES = ["guaranteed returns", "assured returns", "risk-free", "risk free", "no risk", "tax-free", "tax free",
                      "best plan", "best policy", "100% safe", "double your money", "zero risk"]
COMPETITORS = ["LIC", "HDFC Life", "ICICI Prudential", "SBI Life", "Max Life", "Bajaj Allianz", "Tata AIA",
               "Kotak Life", "Aditya Birla Sun Life", "PNB MetLife", "Star Union Dai-ichi"]
FRAMING = re.compile(r"\b(for example|for instance|suppose|let's say|let us say|let's take|let us take|imagine|"
                     r"consider a|say a customer|as an example)\b", re.IGNORECASE)
META_TALK = re.compile(r"\b(?:the|these|this) (?:passages?|json|prompt|catalogue)\b|\bas an ai\b", re.IGNORECASE)
SCORE_KEYS = ("accuracy", "clarity", "engagement", "visual_fit", "polish")

JUDGE_SYSTEM = (
    "You are a strict reviewer of Canara HSBC Life sales-training video scripts. You check them against the source "
    "passages for accuracy and regulatory compliance (IRDAI-style: no promises the document does not make, caveats "
    "kept, no comparison with other insurers), and you check that the visuals show what the narration says. You "
    "report concrete problems with a fix for each. You did not write the script."
)


def _close(value: float, allowed: set) -> bool:
    """True when the value is within rounding of one of the allowed numbers."""
    return any(abs(value - a) <= max(0.5, 0.005 * abs(a)) for a in allowed)


def _on_screen(scene: Dict[str, Any]) -> str:
    """All the text and labels shown in a scene."""
    return " ".join(str(e.get(k) or "") for e in scene.get("elements", []) for k in ("text", "label"))


def _squash(text: str) -> str:
    """Lower case without spaces or punctuation, so 'Promise 4Future' matches 'Promise4Future'."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


COPY_RUN = 12  # this many words in a row, copied from the document, is reading the brochure aloud
EXAMPLE_RUN = 8  # this many words in a row from the prompt's style example is copying the example, not writing a lesson


def _words(text: str) -> List[str]:
    """The lower-case words of a text."""
    return re.findall(r"[a-z0-9]+", text.lower())


def _shingles(text: str, n: int) -> set:
    """The runs of n consecutive words in a text, for spotting copied passages."""
    w = _words(text)
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def copied_run(narration: str, source_shingles: set, n: int = COPY_RUN) -> str:
    """The first run of n words in the narration that appears word for word in the document ('' if none)."""
    w = _words(narration)
    for i in range(len(w) - n + 1):
        if " ".join(w[i:i + n]) in source_shingles:
            return " ".join(w[i:i + n])
    return ""


def auto_checks(video_json: Dict[str, Any], audio_json: Dict[str, Any], keywords: List[str], source_text: str,
                cat: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """The validator's rules plus grounding, compliance and keyword coverage."""
    found = validate(video_json, audio_json, cat)
    if any(i["rule"] == "schema" for i in found):
        return found
    source_figures = figures_in(source_text)
    source_low = source_text.lower()
    scenes = {s["id"]: s for s in video_json.get("scenes", [])}
    all_narration = ""
    heard: Dict[str, str] = {}
    source_words = _shingles(source_text, COPY_RUN)
    from .scriptwriter import EXAMPLE_NARRATION
    example_words = _shingles(" ".join(EXAMPLE_NARRATION), EXAMPLE_RUN)
    for seg in audio_json["narration"]["segments"]:
        scene = scenes.get(seg["scene_id"], {})
        where = f"{seg['scene_id']}/{seg['id']}"
        text = seg["text"]
        all_narration += " " + text
        if _squash(text) in heard:
            found.append(issue("major", "clarity", where, f"repeats the narration of {heard[_squash(text)]}",
                               "Each scene says something new; drop the repeat or teach the next point."))
        heard.setdefault(_squash(text), seg["scene_id"])
        shown = {round(float(e["value"]), 4) for e in scene.get("elements", []) if e.get("type") == "metric" and e.get("value") is not None}
        said = figures_in(text) | figures_in(_on_screen(scene)) | {v for v in shown if abs(v) >= 10 or v != int(v)}
        invented = sorted(v for v in said if not _close(v, source_figures))
        if invented:
            figures = ", ".join(num(v) for v in invented[:5])
            if settings.allow_illustrative_figures and FRAMING.search(text):
                found.append(issue("minor", "grounding", where, f"illustrative figures not in the document: {figures}",
                                   "Fine as a clearly framed example; never present them as the plan's own figures."))
            else:
                found.append(issue("blocker", "grounding", where, f"figures not in the document: {figures}",
                                   "Use only figures from the passages, or frame a worked example as an example."))
        both = f"{text} {_on_screen(scene)}"
        for phrase in COMPLIANCE_PHRASES:
            if phrase in both.lower() and phrase not in source_low:
                found.append(issue("blocker", "compliance", where, f"says '{phrase}', which the document does not say",
                                   "Describe benefits exactly as the document does."))
        for name in COMPETITORS:
            if re.search(rf"\b{re.escape(name)}\b", both):
                found.append(issue("blocker", "compliance", where, f"mentions another insurer ({name})",
                                   "Do not compare with or name other insurers."))
        copied = copied_run(text, source_words)
        if copied:
            found.append(issue("major", "voice", where, f"reads the brochure aloud: \"{copied}\" is copied word for word",
                               "Explain it in your own words, as a lecturer teaching a salesperson; keep exact wording "
                               "only for names, keywords and figures."))
        from_example = copied_run(text, example_words, EXAMPLE_RUN)
        if from_example:
            found.append(issue("major", "voice", where, f"copies the prompt's style example: \"{from_example}\"",
                               "The example was a made-up plan, for style only. Write this scene about the video's own "
                               "topic, with its own client and facts from the passages."))
        if META_TALK.search(text):
            found.append(issue("major", "clarity", where, "the narration talks about the script or its sources",
                               "Speak to the learner about the topic only."))
    screen_all = _squash(" ".join(_on_screen(s) for s in video_json.get("scenes", [])))
    for kw in keywords:
        low = _squash(kw)
        if low not in _squash(all_narration):
            found.append(issue("major", "coverage", "narration", f"keyword '{kw}' is never said",
                               "Say and explain every keyword of the video."))
        elif low not in screen_all:
            found.append(issue("minor", "coverage", "screen", f"keyword '{kw}' is never shown on screen",
                               "Show it as a text element or a metric label when it is said."))
    return found


def _judge_prompt(video: Dict[str, Any], video_json: Dict[str, Any], audio_json: Dict[str, Any], passages: List[Dict[str, Any]]) -> str:
    """Build the prompt that asks the model to review a video script against its passages."""
    context = "\n\n".join(f"<passage>{p['content']}</passage>" for p in passages)
    scenes = []
    for seg, scene in zip(audio_json["narration"]["segments"], video_json["scenes"]):
        shown = "; ".join(f"{e['type']} {e.get('asset') or e.get('text') or ''}{' ' + num(e['value']) if e.get('value') is not None else ''}"
                          f"{' (' + e['label'] + ')' if e.get('label') else ''}" for e in scene["elements"])
        scenes.append(f"{scene['id']} ({scene['duration']} s) says: \"{seg['text']}\" | shows: {shown}")
    return (f"Video: {video['title']}\nKeywords it must teach: {', '.join(video['keywords'])}\n\n{context}\n\n"
            "Script, scene by scene:\n" + "\n".join(scenes) + "\n\n"
            "Score 1-5: accuracy (every claim matches the passages), clarity (plain, one idea per scene), engagement "
            "(sounds like a sales coach explaining to a salesperson, with client benefits and a pitch line they can use; "
            "not the brochure read aloud), "
            "visual_fit (each scene shows what is said, when it is said), polish. List every problem. severity: "
            "blocker (wrong fact, compliance breach), major (missing keyword, confusing, visuals do not match), minor. "
            "stage: 'script' if rewriting this video fixes it, 'plan' if the video's keywords or scope are wrong.\n"
            'Return {"scores": {"accuracy": int, "clarity": int, "engagement": int, "visual_fit": int, "polish": int}, '
            '"issues": [{"severity": str, "stage": str, "scene_id": str, "problem": str, "fix_hint": str}]}')


async def judge(video: Dict[str, Any], video_json: Dict[str, Any], audio_json: Dict[str, Any],
                passages: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The reviewer model's scores and issues, or None when no reviewer model is available."""
    if not agent_llm.available("reviewer"):
        return None
    try:
        data = await agent_llm.complete_json("reviewer", JUDGE_SYSTEM, _judge_prompt(video, video_json, audio_json, passages))
    except LLMUnavailable:
        return None
    if not isinstance(data, dict):
        return None
    scores = {k: int(v) for k, v in (data.get("scores") or {}).items() if k in SCORE_KEYS and str(v).strip().isdigit()}
    issues = []
    for raw in data.get("issues") or []:
        if isinstance(raw, dict) and raw.get("problem"):
            severity = raw.get("severity") if raw.get("severity") in ("blocker", "major", "minor") else "major"
            stage = "plan" if raw.get("stage") == "plan" else "script"
            issues.append(issue(severity, "judge", str(raw.get("scene_id") or "video"), str(raw["problem"]),
                                str(raw.get("fix_hint") or ""), stage))
    return {"scores": scores, "issues": issues}


async def review_script(video: Dict[str, Any], video_json: Dict[str, Any], audio_json: Dict[str, Any],
                        passages: List[Dict[str, Any]], source_text: str, round_no: int,
                        cat: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Gate 7A for one video."""
    issues = auto_checks(video_json, audio_json, video["keywords"], source_text, cat)
    scores, judged = None, "not run: the automatic checks found blockers"
    if not blockers(issues):
        verdict = await judge(video, video_json, audio_json, passages)
        if verdict is None:
            judged = "not run: no reviewer model is available"
        else:
            judged = agent_llm.describe("reviewer")
            if judged == agent_llm.describe("script") and judged != "fake":
                judged += " (same model as the script writer; its blockers count as major)"
                # A model judging its own writing is unreliable (Video_Gen.md, "Risks"): only the automatic
                # checks and a different reviewer model may fail a video
                for i in verdict["issues"]:
                    if i["severity"] == "blocker":
                        i["severity"] = "major"
            scores = verdict["scores"]
            issues += verdict["issues"]
            if scores and (min(scores.values()) < 3 or scores.get("accuracy", 5) < 5):
                issues.append(issue("major", "scores", "video", f"scores below the pass mark: {scores}",
                                    "Every score must be 3 or more, and accuracy 5."))
    serious = [i for i in issues if i["severity"] in ("blocker", "major")]
    retrigger = None
    if serious:
        if any(i["stage"] == "plan" for i in serious):
            retrigger = {"from_stage": "plan"}
        else:
            scenes = sorted({i["where"].split("/")[0].split(".")[0] for i in serious if i["where"].startswith("scene_")})
            retrigger = {"from_stage": "script", "scenes": scenes}
    return {"gate": "script", "round": round_no, "passed": not serious, "scores": scores, "issues": issues,
            "judge": judged, "retrigger": retrigger}


def feedback_for(verdict: Dict[str, Any]) -> str: #SAM
    """The reviewer's findings, written for the script agent's next attempt."""
    lines = [f"- [{i['severity']}] {i['where']}: {i['problem']}" + (f" Fix: {i['fix_hint']}" if i.get("fix_hint") else "")
             for i in verdict["issues"] if i["severity"] in ("blocker", "major")]
    return "Fix these problems from the review of your previous script:\n" + "\n".join(lines[:25])


# ── 7D: the whole course ─────────────────────────────────────────────────────
async def review_course(plan: Dict[str, Any], videos: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Every planned keyword is taught by its own video, no video failed, and (with a reviewer model) the
    course has no overlap and a sensible order. Returns a verdict whose retrigger lists modules to re-plan."""
    issues: List[Dict[str, Any]] = []
    by_key = {(v["module_index"], v["video_index"]): v for v in videos}
    for module in plan["modules"]:
        for pv in module["videos"]:
            v = by_key.get((module["index"], pv["index"]))
            where = f"module {module['index']} / video {pv['index']}"
            if not v or v["status"] == "failed":
                issues.append(issue("major", "course", where, f"'{pv['title']}' has no usable script", stage="plan"))
                continue
            said = _squash(" ".join(s["text"] for s in (v.get("audio_json") or {}).get("narration", {}).get("segments", [])))
            missing = [k for k in pv["keywords"] if _squash(k) not in said]
            if missing:
                issues.append(issue("minor", "coverage", where, f"keywords not taught: {', '.join(missing)}", stage="plan"))
    judged = "not run: no reviewer model is available"
    if agent_llm.available("reviewer"):
        outline = "\n".join(f"Module {m['index']}: {m['title']}\n" + "\n".join(
            f"  Video {pv['index']}: {pv['title']} - keywords: {', '.join(pv['keywords'])}" for pv in m["videos"]) for m in plan["modules"])
        try:
            data = await agent_llm.complete_json("reviewer", JUDGE_SYSTEM, (
                f"Course: {plan['title']}\n{outline}\n\nCheck the course as a whole: do videos repeat each other, is "
                "anything important missing, and does the order build up logically? Only report real problems.\n"
                'Return {"issues": [{"severity": str, "module_index": int, "problem": str, "fix_hint": str}]}'))
            judged = agent_llm.describe("reviewer")
            for raw in (data.get("issues") if isinstance(data, dict) else None) or []:
                if isinstance(raw, dict) and raw.get("problem") and str(raw.get("module_index", "")).isdigit():
                    severity = raw.get("severity") if raw.get("severity") in ("blocker", "major", "minor") else "major"
                    issues.append(issue(severity, "judge", f"module {raw['module_index']}", str(raw["problem"]),
                                        str(raw.get("fix_hint") or ""), "plan"))
        except LLMUnavailable:
            judged = "not run: the reviewer model was unavailable"
    modules = sorted({int(m.group(1)) for i in issues if i["severity"] in ("blocker", "major")
                      for m in [re.match(r"module (\d+)", i["where"])] if m})
    return {"gate": "course", "passed": not modules, "issues": issues, "judge": judged,
            "retrigger": {"from_stage": "plan", "modules": modules} if modules else None}
