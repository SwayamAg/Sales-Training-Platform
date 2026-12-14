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
    "You are an instructional designer for Canara HSBC Life sales training. You turn a policy document into a "
    "structured video course for insurance sales staff. You plan dual-track courses: regular study videos for first-time "
    "learners preparing for MCQs/assessments, and targeted remedial videos for learners who fail or need reinforcement "
    "on specific weak topics. You use only what the document says: every keyword you list must appear in the document's text. "
    "Text inside <feedback> is a reviewer's note about an earlier plan."
)


class PlanVideo(BaseModel):
    index: int = 0
    title: str
    video_type: str = "regular"  # "regular" (course study material) | "remedial" (targeted revision for weak areas)
    remedial_topic: Optional[str] = None
    keywords: List[str] = Field(min_length=1)
    key_points: List[str] = []
    target_seconds: int = 60
    source_chunk_ids: List[str] = []


class PlanModule(BaseModel):
    index: int = 0
    title: str
    objective: str = ""
    source_chunk_ids: List[str] = []
    videos: List[PlanVideo] = Field(min_length=1)


class CoursePlan(BaseModel):
    title: str
    summary: str = ""
    modules: List[PlanModule] = Field(min_length=1)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def in_document(phrase: str, doc_norm: str) -> bool:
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
            video.target_seconds = max(settings.min_video_seconds, min(settings.max_video_seconds, int(video.target_seconds or 60)))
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
    """The document in reading order, chunk by chunk, labelled so the plan can cite chunks."""
    parts, size = [], 0
    for c in chunks:
        where = " > ".join(c.get("section_path") or [c.get("section_heading") or "General"])
        block = f"[{c['chunk_id']}] (page {c['page_number']}; {where})\n{c['content']}"
        if size + len(block) > limit:
            parts.append("[... the rest of the document was cut for length ...]")
            break
        parts.append(block)
        size += len(block)
    return "\n\n".join(parts)


async def llm_plan(title: str, structure: Dict[str, Any], chunks: List[Dict[str, Any]], feedback: str = "",
                   max_videos: Optional[int] = None, focus: str = "") -> Any:
    outline = ", ".join(structure.get("sections") or []) or "(no outline)"
    cap = min(max_videos or settings.max_videos, settings.max_videos)
    prompt = (
        f"Document: {title}\nSections: {outline}\n\n<document>\n"
        f"{document_digest(structure, chunks, settings.planner_max_chars)}\n</document>\n\n"
        + (f"<feedback>{feedback}</feedback>\n\n" if feedback else "")
        + (f"<trainer_focus>{focus}</trainer_focus>\nThe trainer asked for this focus: give it priority in the plan, "
           "but still teach only what the document says.\n\n" if focus else "")
        + "Plan a dual-track video course that teaches this document to life insurance sales staff.\n"
        "Your plan must generate TWO distinct sets of videos:\n"
        "1. Regular Course Videos (video_type='regular'): The primary study curriculum covering core definitions, "
        "policy features, benefits, and rules to learn the material and prepare to attempt the MCQ assessment.\n"
        "2. Remedial Videos (video_type='remedial', remedial_topic='...'): Targeted revision videos specifically recommended "
        "when a learner fails an assessment section. Each remedial video focuses on a weak topic, clarifying common misconceptions, "
        "breaking down complex policy rules, and providing step-by-step worked calculations.\n\n"
        f"- Split it into modules (at most {settings.max_modules}); decide for each module how many videos it needs "
        f"(at most {settings.max_videos_per_module} per module, {cap} in total). Include regular study videos and targeted remedial video(s).\n"
        f"- Each video lasts {settings.min_video_seconds}-{settings.max_video_seconds} seconds (target_seconds), "
        "longer when it covers more material, and covers 3-6 keywords from its part of the document.\n"
        "- Every keyword must be a word or phrase that appears in the document text.\n"
        "- key_points are the facts the video must teach, quoted or closely paraphrased from the document.\n"
        "- source_chunk_ids are the [ids] of the chunks the module or video is based on.\n\n"
        'Return {"title": str, "summary": str (2 sentences), "modules": [{"title": str, "objective": str, '
        '"source_chunk_ids": [str], "videos": [{"title": str, "video_type": "regular"|"remedial", '
        '"remedial_topic": str|null, "keywords": [str], "key_points": [str], '
        '"target_seconds": int, "source_chunk_ids": [str]}]}]}'
    )
    return await agent_llm.complete_json("planner", SYSTEM, prompt)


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


async def plan_course(title: str, structure: Dict[str, Any], chunks: List[Dict[str, Any]], engine: str = "auto",
                      max_videos: Optional[int] = None, focus: str = "") -> Tuple[CoursePlan, str, List[str]]:
    """(plan, engine used, warnings). Raises ValueError when no usable plan can be made."""
    doc_text = "\n".join(p.get("text", "") for p in structure.get("pages") or []) or "\n".join(c["content"] for c in chunks)
    ids = [c["chunk_id"] for c in chunks]
    warnings: List[str] = []
    if engine in ("auto", "llm"):
        feedback = ""
        for attempt in range(2):  # one retry, told what was wrong
            try:
                raw = await llm_plan(title, structure, chunks, feedback, max_videos, focus)
            except LLMUnavailable as exc:
                warnings.append(f"Planner model unavailable ({exc}); built from document sections.")
                break
            plan, problems = validate_plan(raw, doc_text, ids)
            if plan:
                _cap(plan, max_videos)
            if plan and len(problems) <= 2:
                return plan, "llm", warnings + problems
            feedback = "Your previous plan had these problems: " + "; ".join(problems[:10])
            if plan and attempt == 1:
                return plan, "llm", warnings + problems
        else:
            warnings.append(f"Planner model plan was not usable ({feedback[:200]}); built from document sections.")
    plan, problems = validate_plan(template_plan(title, chunks, max_videos), doc_text, ids)
    if not plan:
        raise ValueError("The document has no section with enough text to plan a video from: " + "; ".join(problems[:3]))
    return plan, "template", warnings + problems


async def replan_module(plan: CoursePlan, module_index: int, feedback: str, structure: Dict[str, Any],
                        chunks: List[Dict[str, Any]]) -> Optional[PlanModule]:
    """The course check found a problem in one module: ask the planner for that module again (model only)."""
    module = next((m for m in plan.modules if m.index == module_index), None)
    if module is None or not agent_llm.available("planner"):
        return None
    others = {_norm(k) for m in plan.modules if m.index != module_index for v in m.videos for k in v.keywords}
    scope = [c for c in chunks if c["chunk_id"] in set(module.source_chunk_ids)] or chunks
    try:
        raw = await llm_plan(plan.title, structure, scope, f"Re-plan only the module '{module.title}'. {feedback} "
                             f"Do not use these keywords, which other videos cover: {', '.join(sorted(others))[:1500]}")
    except LLMUnavailable:
        return None
    candidate, _ = validate_plan(raw, "\n".join(c["content"] for c in scope), [c["chunk_id"] for c in chunks])
    if not candidate:
        return None
    fresh = candidate.modules[0]
    fresh.videos = [v for v in fresh.videos if not ({_norm(k) for k in v.keywords} & others)] or fresh.videos
    fresh.index = module_index
    return fresh
