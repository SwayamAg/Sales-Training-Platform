"""Step 1: the planner agent reads the whole document and plans the course:
modules -> videos -> keywords, with a target length per video.

engine 'llm' asks the planner model; 'template' builds the plan offline from the document's
own sections and facts; 'auto' tries the model first. Every plan is validated against the
document: keywords must appear in it, each keyword belongs to one video, and the caps hold."""
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field, ValidationError

from ..grounding.facts import extract_facts, is_prose, split_sentences
from ..grounding.llm import LLMUnavailable
from ..grounding.retrieval import STOPWORDS, tokenize
from . import agent_llm
from .config import settings

SYSTEM = (
    "You are the lead instructional designer for Canara HSBC Life sales enablement. You turn a product document "
    "into a video course that makes front-line insurance sales staff confident to explain and pitch the product to "
    "clients. You map the WHOLE document: every product feature, benefit, option, rule and condition is taught by "
    "some video, in an order that builds from 'what is it and who is it for' to 'how it works' to 'rules, conditions "
    "and compliance'. For each video you decide what the salesperson will be able to do afterwards, which client "
    "need it answers in a sales conversation, and how it should look on screen. You use only what the document "
    "says: every keyword you list must appear in the document's text. Text inside <feedback> is a reviewer's note "
    "about an earlier plan."
)

# The answers' shapes, given to a local Ollama model as JSON schemas (structured outputs): a small model
# can no longer leave out a required field, which used to drop whole videos.
VIDEO_ITEM_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "video_type": {"type": "string", "enum": ["regular", "remedial"]},
        "remedial_topic": {"type": ["string", "null"]},
        "learning_objective": {"type": "string"},
        "sales_angle": {"type": "string"},
        "visual_plan": {"type": "string"},
        "keywords": {"type": "array", "minItems": 2, "maxItems": 6, "items": {"type": "string"}},
        "key_points": {"type": "array", "minItems": 2, "items": {"type": "string"}},
        "target_seconds": {"type": "integer"},
        "source_chunk_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "video_type", "learning_objective", "sales_angle", "visual_plan",
                 "keywords", "key_points", "target_seconds", "source_chunk_ids"],
}
OUTLINE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "modules": {"type": "array", "minItems": 1, "items": {
            "type": "object",
            "properties": {"title": {"type": "string"}, "objective": {"type": "string"},
                           "source_chunk_ids": {"type": "array", "minItems": 1, "items": {"type": "string"}}},
            "required": ["title", "objective", "source_chunk_ids"],
        }},
    },
    "required": ["title", "summary", "modules"],
}
ONE_VIDEO_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {**{k: v for k, v in VIDEO_ITEM_SCHEMA["properties"].items()
                      if k not in ("video_type", "source_chunk_ids", "remedial_topic")},
                   "needs_remedial": {"type": "boolean"}, "remedial_topic": {"type": ["string", "null"]}},
    "required": ["title", "learning_objective", "sales_angle", "visual_plan", "keywords", "key_points",
                 "target_seconds", "needs_remedial"],
}
VIDEOS_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"videos": {"type": "array", "minItems": 1, "items": VIDEO_ITEM_SCHEMA}},
    "required": ["videos"],
}


class PlanVideo(BaseModel):
    """One planned video: its title, type, objective, keywords and source chunks."""
    index: int = 0
    title: str
    video_type: str = "regular"  # "regular" (course study material) | "remedial" (targeted revision for weak areas)
    remedial_topic: Optional[str] = None
    learning_objective: str = ""  # what the salesperson can do after watching
    sales_angle: str = ""  # the client need or question this answers in a sales conversation
    visual_plan: str = ""  # one-line storyboard: how the video looks on screen
    keywords: List[str] = Field(min_length=1)
    key_points: List[str] = []
    target_seconds: int = Field(default_factory=lambda: settings.default_video_seconds)
    source_chunk_ids: List[str] = []


class PlanModule(BaseModel):
    """One planned module and its videos."""
    index: int = 0
    title: str
    objective: str = ""
    source_chunk_ids: List[str] = []
    videos: List[PlanVideo] = Field(min_length=1)


class CoursePlan(BaseModel):
    """The planned course: title, summary and modules."""
    title: str
    summary: str = ""
    modules: List[PlanModule] = Field(min_length=1)


def _norm(text: str) -> str:
    """Lower-case text and keep only letters and digits, for matching phrases."""
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def in_document(phrase: str, doc_norm: str) -> bool:
    """True when the phrase appears in the document as whole words."""
    phrase = _norm(phrase)
    return bool(phrase) and f" {phrase} " in f" {doc_norm} "


# ── Validation ───────────────────────────────────────────────────────────────
def validate_plan(raw: Any, doc_text: str, chunk_ids: List[str]) -> Tuple[Optional[CoursePlan], List[str]]:
    """(the cleaned plan or None, problems found). Keywords not in the document are dropped; a video left
    with fewer than two keywords is dropped; caps are applied; indexes are renumbered."""
    problems: List[str] = []
    # A small model sometimes leaves a field out of one video; drop that video, not the whole plan
    if isinstance(raw, dict) and isinstance(raw.get("modules"), list):
        for module in raw["modules"]:
            if not isinstance(module, dict) or not isinstance(module.get("videos"), list):
                continue
            kept = []
            for video in module["videos"]:
                try:
                    PlanVideo.model_validate(video)
                    kept.append(video)
                except ValidationError as exc:
                    title = video.get("title") if isinstance(video, dict) else None
                    problems.append(f"video '{title or '?'}' was incomplete ({exc.errors()[0]['msg']} at "
                                    f"{'.'.join(str(p) for p in exc.errors()[0]['loc'])}); it was dropped")
            module["videos"] = kept
        raw["modules"] = [m for m in raw["modules"] if not isinstance(m, dict) or m.get("videos")]
    try:
        plan = CoursePlan.model_validate(raw)
    except ValidationError as exc:
        return None, [f"the plan does not match the expected shape: {exc.errors()[0]['msg']} at "
                      f"{'.'.join(str(p) for p in exc.errors()[0]['loc'])}"]
    doc_norm, known = _norm(doc_text), set(chunk_ids)
    seen_keywords: Dict[Tuple[str, str], str] = {}
    modules: List[PlanModule] = []
    total_videos = 0
    for module in plan.modules[:settings.max_modules]:
        videos: List[PlanVideo] = []
        for video in module.videos[:settings.max_videos_per_module]:
            if total_videos >= settings.max_videos:
                problems.append(f"more than {settings.max_videos} videos planned; the rest were dropped")
                break
            vtype = (getattr(video, "video_type", "regular") or "regular").lower()
            video.video_type = "remedial" if "remedial" in vtype else "regular"
            keywords = []
            for kw in video.keywords:
                key = _norm(kw)
                if not in_document(kw, doc_norm):
                    problems.append(f"keyword '{kw}' ({video.title}) is not in the document")
                elif (video.video_type, key) in seen_keywords:
                    problems.append(f"keyword '{kw}' is planned for both '{seen_keywords[(video.video_type, key)]}' and '{video.title}'")
                elif kw.strip():
                    seen_keywords[(video.video_type, key)] = video.title
                    keywords.append(kw.strip())
            if len(keywords) < 2:
                problems.append(f"video '{video.title}' has fewer than two keywords from the document; it was dropped")
                continue
            video.keywords = keywords[:6]
            video.target_seconds = max(settings.min_video_seconds, min(settings.max_video_seconds, int(video.target_seconds or settings.default_video_seconds)))
            video.source_chunk_ids = [c for c in video.source_chunk_ids if c in known]
            videos.append(video)
            total_videos += 1
        if videos:
            module.videos = videos
            module.source_chunk_ids = [c for c in module.source_chunk_ids if c in known]
            modules.append(module)
    if len(plan.modules) > settings.max_modules:
        problems.append(f"more than {settings.max_modules} modules planned; the rest were dropped")
    if not modules:
        return None, problems + ["no usable video is left in the plan"]
    for m, module in enumerate(modules, start=1):
        module.index = m
        for v, video in enumerate(module.videos, start=1):
            video.index = v
            if not video.source_chunk_ids:
                video.source_chunk_ids = list(module.source_chunk_ids)
    plan.modules = modules
    return plan, problems


# ── LLM planner ──────────────────────────────────────────────────────────────
def document_digest(structure: Dict[str, Any], chunks: List[Dict[str, Any]], limit: int) -> str:
    """The whole document in reading order, chunk by chunk, labelled so the plan can cite chunks.
    Every chunk is included: when the text is longer than `limit`, each chunk is trimmed to its share
    (longer chunks keep more), so the planner sees every section instead of only the first pages."""
    blocks = []
    for c in chunks:
        where = " > ".join(c.get("section_path") or [c.get("section_heading") or "General"])
        blocks.append((f"[{c['chunk_id']}] (page {c['page_number']}; {where})\n", " ".join((c["content"] or "").split())))
    total = sum(len(head) + len(body) for head, body in blocks)
    if total <= limit:
        return "\n\n".join(head + body for head, body in blocks)
    room = max(200 * len(blocks), limit - sum(len(head) for head, _ in blocks))
    text_total = sum(len(body) for _, body in blocks) or 1
    parts = []
    for head, body in blocks:
        share = max(200, int(room * len(body) / text_total))
        parts.append(head + (body if len(body) <= share else body[:share].rsplit(" ", 1)[0] + " …"))
    return "\n\n".join(parts)


def _substantive(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Chunks with enough text to teach from (headings, banners and footers excluded)."""
    return [c for c in chunks if len((c.get("content") or "").split()) >= 40]


def coverage_gaps(plan: "CoursePlan", chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Substantive chunks no video covers: not cited by any video and containing none of the plan's keywords."""
    cited = {cid for m in plan.modules for v in m.videos for cid in v.source_chunk_ids}
    keys = [_norm(k) for m in plan.modules for v in m.videos for k in v.keywords]
    gaps = []
    for c in _substantive(chunks):
        text = f" {_norm(c['content'])} "
        if c["chunk_id"] not in cited and not any(k and f" {k} " in text for k in keys):
            gaps.append(c)
    return gaps


# ── LLM planner: in two steps ────────────────────────────────────────────────
# A small local model asked for a whole course in one answer nested modules inside each other, cut the
# course to three videos and skipped a third of the document; asked for a module's videos at once, it
# planned one video and left most of the module untaught. So the plan is made in steps that each fit
# such a model: (a) a module map that assigns every chunk of the document to one module, then (b) each
# module is cut into video-sized parts in reading order and the model plans one video per part. Every
# chunk belongs to a video by construction, so nothing in the document is left untaught.
MODULE_PREFIX = re.compile(r"^\s*(?:module|video|part|section)\s*\d+\s*[:.\-–—]\s*", re.IGNORECASE)


def _clean_title(title: Any) -> str:
    """Remove a leading 'Module N:' from a title."""
    return MODULE_PREFIX.sub("", str(title or "")).strip() or str(title or "").strip()


def _chunk_label(c: Dict[str, Any]) -> str:
    """A chunk's label for prompts: its id, page and section path."""
    return f"[{c['chunk_id']}] (page {c['page_number']}; {' > '.join(c.get('section_path') or [c.get('section_heading') or 'General'])})"


async def llm_outline(title: str, structure: Dict[str, Any], chunks: List[Dict[str, Any]], focus: str = "",
                      feedback: str = "") -> Any:
    """Step (a): the module map, every chunk assigned to a module, in teaching order."""
    outline = ", ".join(structure.get("sections") or []) or "(no outline)"
    prompt = (
        f"Document: {title}\nSections: {outline}\n\n<document>\n"
        f"{document_digest(structure, chunks, settings.planner_max_chars)}\n</document>\n\n"
        + (f"<feedback>{feedback}</feedback>\n\n" if feedback else "")
        + (f"<trainer_focus>{focus}</trainer_focus>\nThe trainer asked for this focus: give it priority, but still "
           "cover the whole document.\n\n" if focus else "")
        + "MODULE MAP. Plan the modules of a video course that teaches this whole document to life insurance sales "
        "staff, so they can explain the product and pitch it to clients.\n"
        f"- 2 to {settings.max_modules} modules, in teaching order: product at a glance and who it suits → benefits and "
        "how they work → options, premiums and calculations → rules, conditions, tax and compliance.\n"
        "- Assign EVERY chunk [id] with teachable content to exactly one module (source_chunk_ids). Chunks that belong "
        "together (a benefit and its table) go to the same module.\n"
        "- title: a short module name (no 'Module 1:' prefix). objective: what the salesperson can do after the module.\n"
        'Return {"title": str (the course title), "summary": str (2 sentences), "modules": [{"title": str, '
        '"objective": str, "source_chunk_ids": [str]}]}'
    )
    return await agent_llm.complete_json("planner", SYSTEM, prompt, OUTLINE_SCHEMA)


def assign_chunks(raw_modules: List[Any], chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The module map made complete: every chunk belongs to exactly one module (the first that cites it).
    A chunk no module cites joins the module of the chunk before it in reading order (or after it, at the
    start). With no usable citations at all, the chunks are split across the modules in reading order."""
    mods = [m for m in raw_modules if isinstance(m, dict) and _clean_title(m.get("title"))][:settings.max_modules]
    if not mods or not chunks:
        return []
    ids = [c["chunk_id"] for c in chunks]
    known = set(ids)
    owner: Dict[str, int] = {}
    for mi, m in enumerate(mods):
        for cid in m.get("source_chunk_ids") or []:
            if cid in known and cid not in owner:
                owner[cid] = mi
    if not owner:
        per = -(-len(ids) // len(mods))
        owner = {cid: min(i // per, len(mods) - 1) for i, cid in enumerate(ids)}
    last = None
    for cid in ids:
        if cid in owner:
            last = owner[cid]
        elif last is not None:
            owner[cid] = last
    first = next(owner[cid] for cid in ids if cid in owner)
    for cid in ids:
        owner.setdefault(cid, first)
    out = []
    for mi, m in enumerate(mods):
        mine = [c for c in chunks if owner[c["chunk_id"]] == mi]
        if not mine:
            continue
        if not _substantive(mine) and out:  # only headings or footers: they belong with the module before
            out[-1]["chunks"].extend(mine)
            continue
        out.append({"title": _clean_title(m.get("title")), "objective": str(m.get("objective") or ""), "chunks": mine})
    return out


def video_budget(modules: List[Dict[str, Any]], cap: int) -> List[int]:
    """Videos per module: in proportion to the module's text, at least one, at most max_videos_per_module,
    and no more than `cap` in all."""
    weights = [sum(len(c["content"].split()) for c in _substantive(m["chunks"]) or m["chunks"]) for m in modules]
    total = sum(weights) or 1
    budget = [max(1, min(settings.max_videos_per_module, round(cap * w / total))) for w in weights]
    while sum(budget) > cap and max(budget) > 1:
        budget[budget.index(max(budget))] -= 1
    return budget


def _videos_from(data: Any, module_title: str) -> List[Any]:
    """The videos in a module answer: {"videos": [...]}, a bare list, or a whole plan (the module whose
    title matches, else the first)."""
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return []
    if isinstance(data.get("videos"), list):
        return data["videos"]
    modules = [m for m in data.get("modules") or [] if isinstance(m, dict) and isinstance(m.get("videos"), list)]
    match = next((m for m in modules if _norm(_clean_title(m.get("title"))) == _norm(module_title)), None)
    return (match or (modules[0] if modules else {})).get("videos") or []


async def llm_module_videos(course_title: str, module: Dict[str, Any], others: List[str], used_keywords: List[str],
                            budget: int, feedback: str = "", focus: str = "") -> Any:
    """Step (b): the videos of one module, planned from the module's full text."""
    text = document_digest({}, module["chunks"], settings.planner_max_chars)
    prompt = (
        f"Course: {course_title}\nThis module: {module['title']} — {module['objective']}\n"
        f"Other modules (taught elsewhere, do not plan them): {'; '.join(others) or '(none)'}\n\n"
        f"<module_text>\n{text}\n</module_text>\n\n"
        + (f"Keywords other modules already teach (do not reuse): {', '.join(used_keywords)[:1500]}\n\n" if used_keywords else "")
        + (f"<trainer_focus>{focus}</trainer_focus>\n\n" if focus else "")
        + (f"<feedback>{feedback}</feedback>\n\n" if feedback else "")
        + f"VIDEOS FOR ONE MODULE. Plan 1 to {budget} videos that together teach everything in <module_text> "
        "to insurance sales staff. Every chunk's topic is taught by one video; no two videos teach the same thing.\n"
        "- Most videos are video_type 'regular'. Only if this module has a topic that is easy to get wrong (a "
        "calculation, a condition, a rule with exceptions) may one video be 'remedial', with remedial_topic naming "
        "the weak spot.\n"
        "- title: what the video teaches, in plain words (no 'Module' or 'Video' prefix).\n"
        f"- target_seconds: {settings.min_video_seconds}-{settings.max_video_seconds}, longer when it covers more.\n"
        "- keywords: 3-6 words or phrases copied exactly from <module_text> (they are checked against it).\n"
        "- key_points: 3-5 facts the video must teach, closely paraphrased from <module_text>, with its exact figures.\n"
        "- learning_objective: what the salesperson can do after watching, e.g. 'Explain how the maturity benefit is "
        "paid and when it is higher than the premiums paid'.\n"
        "- sales_angle: the client need, question or objection this answers in a sales conversation, e.g. "
        "'A client asks what happens to their money if they stop paying'.\n"
        "- visual_plan: one sentence on how it looks: the opening client situation, the key figure or comparison "
        "shown, the closing pitch line.\n"
        "- source_chunk_ids: the [ids] of the chunks the video teaches.\n"
        'Return {"videos": [{"title": str, "video_type": "regular"|"remedial", "remedial_topic": str|null, '
        '"learning_objective": str, "sales_angle": str, "visual_plan": str, "keywords": [str], "key_points": [str], '
        '"target_seconds": int, "source_chunk_ids": [str]}]}'
    )
    return await agent_llm.complete_json("planner", SYSTEM, prompt, VIDEOS_SCHEMA)


def split_for_videos(chunks: List[Dict[str, Any]], n: int) -> List[List[Dict[str, Any]]]:
    """A module's chunks in reading order, cut into at most n groups of about equal text, preferring to cut
    where the section changes. Every chunk is in exactly one group, so every part is taught by some video."""
    if n <= 1 or len(chunks) <= 1:
        return [list(chunks)]
    size = lambda c: max(1, len((c.get("content") or "").split()))
    target = sum(size(c) for c in chunks) / n
    groups: List[List[Dict[str, Any]]] = [[]]
    words = 0
    for c in chunks:
        if groups[-1] and len(groups) < n:
            new_section = (c.get("section_path") or [None])[0] != (groups[-1][-1].get("section_path") or [None])[0]
            if words + size(c) > target * 1.25 or (new_section and words >= target * 0.6):
                groups.append([])
                words = 0
        groups[-1].append(c)
        words += size(c)
    merged: List[List[Dict[str, Any]]] = []
    for g in groups:  # a group of headings or footers only joins the one before it
        if merged and not _substantive(g):
            merged[-1].extend(g)
        else:
            merged.append(g)
    return merged


def _one_video(data: Any) -> Optional[Dict[str, Any]]:
    """The video in a one-video answer: the object itself, or the first video of a list or plan."""
    if isinstance(data, dict) and "keywords" in data:
        return data
    videos = _videos_from(data, "")
    return videos[0] if videos and isinstance(videos[0], dict) else None


async def llm_video(course_title: str, module: Dict[str, Any], group: List[Dict[str, Any]], planned: List[str],
                    used_keywords: List[str], feedback: str = "", focus: str = "") -> Any:
    """Step (b): one video, planned from the text it must teach."""
    text = document_digest({}, group, settings.planner_max_chars // 2)
    prompt = (
        f"Course: {course_title}\nModule: {module['title']} — {module['objective']}\n"
        + (f"Videos already planned in this course: {'; '.join(planned)}\n" if planned else "")
        + f"\n<video_text>\n{text}\n</video_text>\n\n"
        + (f"Keywords other videos already teach (do not reuse): {', '.join(used_keywords)[:1500]}\n\n" if used_keywords else "")
        + (f"<trainer_focus>{focus}</trainer_focus>\n\n" if focus else "")
        + (f"<feedback>{feedback}</feedback>\n\n" if feedback else "")
        + "ONE VIDEO. Plan the single training video that teaches everything in <video_text> to insurance sales "
        "staff, so they can explain it and pitch it to clients.\n"
        "- title: what the video teaches, in plain words (at most 8 words, no 'Module' or 'Video' prefix).\n"
        f"- target_seconds: {settings.min_video_seconds}-{settings.max_video_seconds}, longer when the text covers more.\n"
        "- keywords: 3-6 SHORT terms (1 to 5 words each, e.g. 'Paid-up', 'Policy Term', 'High Premium Booster') "
        "copied exactly from <video_text>. Never a whole sentence.\n"
        "- key_points: 3-5 facts the video must teach, closely paraphrased from <video_text>, with its exact figures.\n"
        "- learning_objective: what the salesperson can do after watching.\n"
        "- sales_angle: the client need, question or objection this answers, e.g. 'A client asks what happens to "
        "their money if they stop paying'.\n"
        "- visual_plan: one sentence: the opening client situation, the key figure or comparison shown, the closing pitch line.\n"
        "- needs_remedial: true only if this topic is easy to get wrong (a calculation, a condition, a rule with "
        "exceptions); then remedial_topic names the weak spot in a few words.\n"
        'Return {"title": str, "learning_objective": str, "sales_angle": str, "visual_plan": str, "keywords": [str], '
        '"key_points": [str], "target_seconds": int, "needs_remedial": bool, "remedial_topic": str|null}'
    )
    return await agent_llm.complete_json("planner", SYSTEM, prompt, ONE_VIDEO_SCHEMA)


def _video_keywords(raw: Dict[str, Any], group: List[Dict[str, Any]], doc_norm: str, used: set) -> Tuple[List[str], List[str]]:
    """(usable keywords, rejected ones): short, copied from the video's text (or the document), not taught elsewhere."""
    group_norm = _norm(" ".join(c["content"] for c in group))
    good, bad = [], []
    for k in raw.get("keywords") or []:
        k = str(k).strip()
        key = _norm(k)
        if key and len(key.split()) <= 6 and (in_document(k, group_norm) or in_document(k, doc_norm)) \
                and key not in used and key not in {_norm(g) for g in good}:
            good.append(k)
        elif key:
            bad.append(k)
    return good[:6], bad


async def plan_video(course_title: str, module: Dict[str, Any], group: List[Dict[str, Any]], planned: List[str],
                     used: set, doc_norm: str, focus: str = "") -> Tuple[Dict[str, Any], List[str]]:
    """(one regular video, notes). The model plans it, asked again once if its keywords are unusable; keywords
    still missing come from the text's own headings and terms, so the video (and its text) is never dropped."""
    notes: List[str] = []
    raw: Dict[str, Any] = {}
    feedback = ""
    for attempt in range(2):
        try:
            raw = _one_video(await llm_video(course_title, module, group, planned, sorted(used), feedback, focus)) or {}
        except LLMUnavailable as exc:
            notes.append(f"a video in '{module['title']}': the planner model failed ({exc})")
            break
        keywords, bad = _video_keywords(raw, group, doc_norm, used)
        if len(keywords) >= 2:
            break
        feedback = (f"Your keywords {', '.join(bad) or '(none)'} are not usable: each must be a short term (1-5 words) "
                    "copied exactly from <video_text> and not one other videos already teach.")
    keywords, bad = _video_keywords(raw, group, doc_norm, used)
    if bad:
        notes.append(f"'{_clean_title(raw.get('title')) or module['title']}': keywords not in its text or taught "
                     f"elsewhere were dropped: {', '.join(bad)[:300]}")
    if len(keywords) < 3:  # fill from the text's own headings, fact topics and terms
        for k in _keyword_candidates(group, module["title"], course_title):
            if len(keywords) >= 4:
                break
            if _norm(k) not in used and _norm(k) not in {_norm(x) for x in keywords} and len(_norm(k).split()) <= 6:
                keywords.append(k)
    points = [str(p) for p in raw.get("key_points") or [] if str(p).strip()] or _key_points(group)
    title = _clean_title(raw.get("title")) or next((p for c in group for p in (c.get("section_path") or [])[:1]), module["title"])
    if not raw:
        notes.append(f"'{title}' was planned from the document's sections")
    video = {"title": title[:90], "video_type": "regular", "remedial_topic": None,
             "learning_objective": str(raw.get("learning_objective") or ""), "sales_angle": str(raw.get("sales_angle") or ""),
             "visual_plan": str(raw.get("visual_plan") or ""), "keywords": keywords, "key_points": points[:5],
             "target_seconds": int(raw.get("target_seconds") or settings.default_video_seconds) if str(raw.get("target_seconds") or "").isdigit() else settings.default_video_seconds,
             "source_chunk_ids": [c["chunk_id"] for c in group],
             "_remedial": str(raw.get("remedial_topic") or "").strip() if raw.get("needs_remedial") else ""}
    return video, notes

#SAM
async def llm_plan(title: str, structure: Dict[str, Any], chunks: List[Dict[str, Any]], feedback: str = "",  
                   max_videos: Optional[int] = None, focus: str = "") -> Tuple[Dict[str, Any], List[str]]:
    """(raw course plan, notes): (a) the module map; (b) each module cut into video-sized parts in reading
    order, one model call per video. Every chunk is taught by a video by construction. Remedial videos are
    added for topics the model marked easy to get wrong, at most one per module, while the cap allows.
    Raises LLMUnavailable when the module map cannot be made."""
    doc_norm = _norm("\n".join(p.get("text", "") for p in structure.get("pages") or []) or "\n".join(c["content"] for c in chunks))
    outline = await llm_outline(title, structure, chunks, focus, feedback)
    modules = assign_chunks((outline.get("modules") or []) if isinstance(outline, dict) else [], chunks)
    if not modules:
        raise LLMUnavailable("The planner model returned no usable module map")
    order = {c["chunk_id"]: i for i, c in enumerate(chunks)}
    cap = min(max_videos or settings.max_videos, settings.max_videos)
    reserve = min(settings.remedial_videos, len(modules)) if cap - settings.remedial_videos >= len(modules) else 0
    budgets = video_budget(modules, cap - reserve)
    notes: List[str] = []
    used: set = set()
    planned: List[str] = []
    out = []
    for module, budget in zip(modules, budgets):
        videos = []
        for group in split_for_videos(sorted(module["chunks"], key=lambda c: order[c["chunk_id"]]), budget):
            video, more = await plan_video(title, module, group, planned, used, doc_norm, focus)
            notes += more
            used |= {_norm(k) for k in video["keywords"]}
            planned.append(video["title"])
            videos.append(video)
        out.append({"title": module["title"], "objective": module["objective"],
                    "source_chunk_ids": [c["chunk_id"] for c in module["chunks"]], "videos": videos})
    room = cap - sum(len(m["videos"]) for m in out)
    for module in out:  # remedial videos: the same text, taught as "getting it right"
        flagged = next((v for v in module["videos"] if v["_remedial"]), None)
        if room <= 0 or not flagged or len(module["videos"]) >= settings.max_videos_per_module:
            continue
        module["videos"].append({**flagged, "title": f"Getting it right: {flagged['_remedial']}"[:90], "video_type": "remedial",
                                 "remedial_topic": flagged["_remedial"]})
        room -= 1
    for module in out:
        for v in module["videos"]:
            v.pop("_remedial", None)
    raw = {"title": str(outline.get("title") or title), "summary": str(outline.get("summary") or ""), "modules": out}
    return raw, notes


# ── Template planner (offline) ───────────────────────────────────────────────
GLOSSARY = ["sum assured", "death benefit", "maturity benefit", "survival benefit", "grace period", "free look period",
            "free-look period", "paid-up", "surrender value", "surrender", "revival", "policy loan", "premium payment term",
            "policy term", "nominee", "rider", "bonus", "loyalty addition", "lapse", "exclusions", "suicide",
            "tax benefits", "income tax", "entry age", "maturity age", "premium", "annual premium", "single premium",
            "limited pay", "regular pay", "guaranteed", "non-linked", "participating", "life cover", "eligibility"]
TITLE_PHRASE = re.compile(r"\b(?:[A-Z][a-zA-Z0-9]+[ -]){1,3}[A-Z][a-zA-Z0-9]+\b")


def _keyword_candidates(chunks: List[Dict[str, Any]], heading: str, title: str) -> List[str]:
    """Keyword candidates in order of preference: the part's sub-headings, fact topics, title-case product
    terms ('Guaranteed Sum Assured') and glossary terms, most frequent first."""
    text = "\n".join(c["content"] for c in chunks)
    low = text.lower()
    found: List[str] = [p for c in chunks for p in (c.get("section_path") or [])[1:]]
    found += [f.topic for f in extract_facts(chunks)]
    banned = {_norm(title), _norm(heading)} | {_norm(w) for w in title.split()}
    phrases = Counter(m.group(0) for m in TITLE_PHRASE.finditer(text))
    filler = {"the", "a", "an", "this", "for", "in", "at", "with", "how", "of", "to", "and", "or", "on", "by",
              "description", "features"}
    found += [ph for ph, _ in phrases.most_common(12)
              if _norm(ph) not in banned and not ph.isupper()  # ALL-CAPS lines are banners and headings
              and _norm(ph).split()[0] not in filler and _norm(ph).split()[-1] not in filler]
    found += sorted((g for g in GLOSSARY if f" {g} " in f" {low} "), key=lambda g: -low.count(g))
    return [f for f in found if _norm(f) and _norm(f) not in banned]


def _key_points(chunks: List[Dict[str, Any]]) -> List[str]:
    """Key sentences from chunks: policy facts first, then readable prose sentences."""
    points = [f.sentence for f in extract_facts(chunks)]
    for c in chunks:
        if c.get("kind") == "table":
            continue
        points += [s for s in split_sentences(c["content"]) if is_prose(s) and 8 <= len(s.split()) <= 40]
    out, seen = [], set()
    for p in points:
        key = _norm(p)
        if key not in seen:
            seen.add(key)
            out.append(p.strip(" …"))
    return out[:5]


def template_plan(title: str, chunks: List[Dict[str, Any]], max_videos: Optional[int] = None) -> Dict[str, Any]:
    """A plan from the document's own sections: one module per top-level section with enough text,
    videos split by sub-section or by size, keywords from headings, fact topics and frequent terms."""
    groups: List[Tuple[str, List[Dict[str, Any]]]] = []
    for c in chunks:
        top = (c.get("section_path") or [c.get("section_heading") or "Overview"])[0]
        if groups and groups[-1][0] == top:
            groups[-1][1].append(c)
        else:
            groups.append((top, [c]))
    merged: List[Tuple[str, List[Dict[str, Any]]]] = []
    for name, cs in groups:  # tiny sections join the one before them
        if merged and sum(c["token_count"] for c in cs) < 80:
            merged[-1][1].extend(cs)
        else:
            merged.append((name, list(cs)))
    cap = min(max_videos or settings.max_videos, settings.max_videos)
    modules, used, total = [], set(), 0
    for name, cs in merged[:settings.max_modules]:
        parts: List[List[Dict[str, Any]]] = [[]]
        for c in cs:  # about 350 tokens of source per video
            if parts[-1] and sum(x["token_count"] for x in parts[-1]) + c["token_count"] > 350:
                parts.append([])
            parts[-1].append(c)
        videos = []
        for i, part in enumerate(parts[:settings.max_videos_per_module], start=1):
            if total >= cap:
                break
            sub = next((p for c in part for p in (c.get("section_path") or [])[1:2]), "")
            keywords = []
            for kw in _keyword_candidates(part, name, title):
                key = _norm(kw)
                if key and key not in used and len(keywords) < 5:
                    used.add(key)
                    keywords.append(kw)
            points = _key_points(part)
            if len(keywords) < 2 or not points:
                continue
            focus = next((k for k in keywords if _norm(k) not in _norm(name)), keywords[0])
            label = sub or (name if len(parts) == 1 else f"{name.rstrip('.')} — {focus[:1].upper()}{focus[1:]}")
            # 1. Regular course video
            videos.append({"title": label, "video_type": "regular", "remedial_topic": None,
                           "keywords": keywords, "key_points": points,
                           "target_seconds": min(settings.max_video_seconds, 30 + 10 * len(points)),
                           "source_chunk_ids": [c["chunk_id"] for c in part]})
            total += 1
            # No remedial video here: a template one only repeated these points under a "Remedial" title.
            # Remedial videos come from the model's plan, which writes them around real weak spots.
        if videos:
            repeats = sum(1 for m in modules if m["title"].split(" (")[0] == name)
            modules.append({"title": name if not repeats else f"{name} ({repeats + 1})", "objective": f"Explain {name.lower()} accurately, in the document's own terms.",
                            "source_chunk_ids": [c["chunk_id"] for c in cs], "videos": videos})
    return {"title": title, "summary": "", "modules": modules}


def _cap(plan: "CoursePlan", max_videos: Optional[int]) -> None:
    """Keep at most max_videos videos (the admin's limit), in plan order; drop modules left empty."""
    if not max_videos:
        return
    left = max_videos
    for module in plan.modules:
        module.videos = module.videos[:max(0, left)]
        left -= len(module.videos)
    plan.modules = [m for m in plan.modules if m.videos]

#SAM
async def plan_course(title: str, structure: Dict[str, Any], chunks: List[Dict[str, Any]], engine: str = "auto",
                      max_videos: Optional[int] = None, focus: str = "") -> Tuple[CoursePlan, str, List[str]]:
    """(plan, engine used, warnings). Raises ValueError when no usable plan can be made."""
    doc_text = "\n".join(p.get("text", "") for p in structure.get("pages") or []) or "\n".join(c["content"] for c in chunks)
    ids = [c["chunk_id"] for c in chunks]
    warnings: List[str] = []
    if engine in ("auto", "llm"):
        try:
            raw, notes = await llm_plan(title, structure, chunks, "", max_videos, focus) 
        except LLMUnavailable as exc:
            warnings.append(f"Planner model unavailable ({exc}); built from document sections.")
        else:
            plan, problems = validate_plan(raw, doc_text, ids)
            if plan:
                _cap(plan, max_videos)
                gaps = coverage_gaps(plan, chunks)
                if gaps:
                    problems.append(f"{len(gaps)} part(s) of the document are not covered by any video: " +
                                    ", ".join(c["chunk_id"] for c in gaps[:12]))
                return plan, "llm", warnings + notes + problems
            warnings.append(f"Planner model plan was not usable ({'; '.join(problems)[:200]}); built from document sections.")
    plan, problems = validate_plan(template_plan(title, chunks, max_videos), doc_text, ids)
    if not plan:
        raise ValueError("The document has no section with enough text to plan a video from: " + "; ".join(problems[:3]))
    return plan, "template", warnings + problems


async def replan_module(plan: CoursePlan, module_index: int, feedback: str, structure: Dict[str, Any],
                        chunks: List[Dict[str, Any]]) -> Optional[PlanModule]:
    """The course check found a problem in one module: ask the planner for that module's videos again (model only)."""
    module = next((m for m in plan.modules if m.index == module_index), None)
    if module is None or not agent_llm.available("planner"):
        return None
    others = {_norm(k) for m in plan.modules if m.index != module_index for v in m.videos for k in v.keywords}
    scope = [c for c in chunks if c["chunk_id"] in set(module.source_chunk_ids)] or chunks
    budget = min(settings.max_videos_per_module, max(1, len(module.videos)))
    try:
        data = await llm_module_videos(plan.title, {"title": module.title, "objective": module.objective, "chunks": scope},
                                       [m.title for m in plan.modules if m.index != module_index], sorted(others), budget,
                                       f"Re-plan only the module '{module.title}'. {feedback}")
    except LLMUnavailable:
        return None
    raw = {"title": plan.title, "modules": [{"title": module.title, "objective": module.objective,
                                             "source_chunk_ids": list(module.source_chunk_ids),
                                             "videos": _videos_from(data, module.title)}]}
    candidate, _ = validate_plan(raw, "\n".join(c["content"] for c in scope), [c["chunk_id"] for c in chunks])
    if not candidate:
        return None
    fresh = candidate.modules[0]
    fresh.videos = [v for v in fresh.videos if not ({_norm(k) for k in v.keywords} & others)] or fresh.videos
    fresh.index = module_index
    return fresh
