"""The script engine (Video_Gen.md, "Current scope"): one course per document.

    plan (step 1) -> for each video: write (2) -> ground + validate (3, 3b) -> review (7A), re-run within limits
                  -> course check (7D), re-plan a module at most `replan_rounds` times
                  -> video.json + audio.json stored, written under scripts_dir and served by the API

Runs as asyncio tasks inside the API process (the work is waiting on models, not CPU)."""
import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

from ..grounding.llm import LLMUnavailable
from ..grounding.retrieval import PdfServiceClient, UpstreamError
from . import planner, reviewer, scriptwriter
from .config import settings
from .contracts import catalogue as load_catalogue
from .course_store import CourseStore
from .validator import blockers, issue

log = logging.getLogger(__name__)
PASSAGES = 8
PASSAGE_CHARS = 1800


def _rank(verdict: Dict[str, Any]):
    """Lower is better: passed first, then fewer blockers, fewer major issues, higher judge scores."""
    severities = [i["severity"] for i in verdict["issues"]]
    scores = verdict.get("scores") or {}
    return (not verdict["passed"], severities.count("blocker"), severities.count("major"),
            -sum(v for v in scores.values() if isinstance(v, (int, float))))


class CourseEngine:
    """Turns a document into a course in the background: plan the modules, write each video's script, review it."""
    def __init__(self, store: CourseStore, pdf: Callable[[], PdfServiceClient]):
        """Keep the store and pdf-service client; limit how many scripts are written at once."""
        self.store = store
        self.pdf = pdf
        self.tasks: Set[asyncio.Task] = set()
        self.slots = asyncio.Semaphore(max(1, settings.script_concurrency))

    # ── task plumbing ─────────────────────────────────────────────────────────
    def spawn(self, coro) -> None:
        """Run a coroutine in the background, keeping a reference until it ends."""
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def resume(self) -> int:
        """After a restart: carry on with courses that were planning or scripting."""
        unfinished = self.store.unfinished_courses()
        for course in unfinished:
            self.spawn(self.run(course["id"], resume=True))
        return len(unfinished)

    async def stop(self) -> None:
        """Cancel every background task and wait for them to end."""
        for task in list(self.tasks):
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    # ── the course ────────────────────────────────────────────────────────────
    async def _document(self, document_id: str):
        """Fetch a document's metadata, chunks and structure from pdf-service."""
        meta, chunks = await self.pdf().fetch_document(document_id)
        try:
            structure = await self.pdf().fetch_structure(document_id)
        except UpstreamError as exc:
            if exc.status_code != 409:  # 409: stored before structures existed; plan from the chunks
                raise
            structure = {"pages": [], "sections": meta.get("sections") or [], "outline": []}
        return meta, chunks, structure

    async def run(self, course_id: str, resume: bool = False) -> None: #SAM
        """Plan a course and write its scripts; with resume, carry on from where it stopped."""
        course = self.store.course(course_id)
        request = course["request"] or {}
        try:
            meta, chunks, structure = await self._document(course["document_id"])
            title = request.get("policy_title") or meta.get("title") or "Training course"
            if not (resume and course.get("plan")):
                self.store.update_course(course_id, status="planning")
                plan, engine, warnings = await planner.plan_course(title, structure, chunks, request.get("engine", "auto"),
                                                                    request.get("max_videos"), request.get("focus") or "")
                plan_dict = plan.model_dump()
                self.store.update_course(course_id, plan=plan_dict, engine=engine, title=plan.title, warnings=warnings)
                self.store.replace_videos(course_id, plan_dict)
                if request.get("plan_only"):
                    self.store.update_course(course_id, status="planned")
                    return
            await self.script_all(course_id, meta, chunks, structure)
        except asyncio.CancelledError:
            raise
        except (UpstreamError, ValueError, LLMUnavailable) as exc:
            detail = getattr(exc, "detail", None) or str(exc)
            self.store.update_course(course_id, status="failed", error=detail[:1000])
        except Exception as exc:  # never leave a course stuck in 'planning'
            log.exception("Course %s failed", course_id)
            self.store.update_course(course_id, status="failed", error=f"{exc.__class__.__name__}: {str(exc)[:900]}")

    async def start_scripts(self, course_id: str) -> None:
        """Script a planned course (after a plan-only run was approved)."""
        course = self.store.course(course_id)
        try:
            meta, chunks, structure = await self._document(course["document_id"])
            await self.script_all(course_id, meta, chunks, structure)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("Course %s failed", course_id)
            self.store.update_course(course_id, status="failed", error=str(getattr(exc, "detail", exc))[:1000])

    async def script_all(self, course_id: str, meta, chunks, structure) -> None: #SAM
        """Write every pending video script of a course, then mark the course done or failed."""
        self.store.update_course(course_id, status="scripting")
        await self._script_videos(course_id, [v for v in self.store.videos(course_id) if v["status"] in ("pending", "running")],
                                  chunks, structure)
        course = self.store.course(course_id)
        self.store.update_course(course_id, status="reviewing")
        verdict = await reviewer.review_course(course["plan"], self.store.videos(course_id))
        replans = course.get("replans") or 0
        if verdict["retrigger"] and replans < settings.replan_rounds:
            plan = planner.CoursePlan.model_validate(course["plan"])
            feedback = "; ".join(i["problem"] for i in verdict["issues"] if i["severity"] in ("blocker", "major"))
            redone = []
            for module_index in verdict["retrigger"]["modules"]:
                fresh = await planner.replan_module(plan, module_index, feedback, structure, chunks)
                if fresh:
                    plan.modules = [fresh if m.index == module_index else m for m in plan.modules]
                    redone.append(module_index)
            if redone:
                plan_dict = plan.model_dump()
                self.store.update_course(course_id, plan=plan_dict, replans=replans + 1)
                for module_index in redone:
                    self.store.replace_videos(course_id, plan_dict, module_index)
                await self._script_videos(course_id, [v for v in self.store.videos(course_id) if v["module_index"] in redone],
                                          chunks, structure)
                verdict = await reviewer.review_course(plan_dict, self.store.videos(course_id))
                verdict["replanned_modules"] = redone
        videos = self.store.videos(course_id)
        usable = [v for v in videos if v["status"] in ("succeeded", "needs_review")]
        self.store.update_course(course_id, review=verdict, status="done" if usable else "failed",
                                 error=None if usable else "No video got a usable script.")

    async def _script_videos(self, course_id: str, videos: List[Dict[str, Any]], chunks, structure) -> None:
        """Write the given video scripts, several at once."""
        source_text = "\n".join(p.get("text", "") for p in structure.get("pages") or []) or "\n".join(c["content"] for c in chunks)
        await asyncio.gather(*(self._guarded(course_id, v["id"], chunks, source_text) for v in videos))

    async def _guarded(self, course_id: str, video_id: str, chunks, source_text: str) -> None:
        """Write one video script within the concurrency limit, recording a failure instead of raising."""
        async with self.slots:
            try:
                await self.script_video(course_id, video_id, chunks, source_text)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception("Script %s failed", video_id)
                self.store.update_video(video_id, status="failed", error=f"{exc.__class__.__name__}: {str(exc)[:900]}")

    # ── one video ─────────────────────────────────────────────────────────────
    async def _passages(self, document_id: str, entry: Dict[str, Any], chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """The passages for a video: the chunks the plan named, plus the best search hits."""
        by_id = {c["chunk_id"]: c for c in chunks}
        picked = [by_id[c] for c in entry.get("source_chunk_ids") or [] if c in by_id][:PASSAGES // 2]
        try:
            hits = await self.pdf().search(document_id, " ".join([entry["title"], *entry["keywords"]])[:500], PASSAGES)
        except UpstreamError:
            hits = []
        seen = {c["chunk_id"] for c in picked}
        for hit in hits:
            if hit["chunk_id"] not in seen and len(picked) < PASSAGES:
                picked.append(hit)
                seen.add(hit["chunk_id"])
        return [{**c, "content": c["content"][:PASSAGE_CHARS]} for c in picked] or chunks[:PASSAGES]

    async def script_video(self, course_id: str, video_id: str, chunks, source_text: str) -> Dict[str, Any]:
        """Write, check and review one video's script, and save it."""
        course = self.store.course(course_id)
        row = self.store.video(video_id)
        entry = row["plan_entry"]
        request = course["request"] or {}
        cat = load_catalogue(settings.catalogue_path)
        vtype = row.get("video_type") or entry.get("video_type", "regular")
        rtopic = row.get("remedial_topic") or entry.get("remedial_topic")
        video = {"video_id": f"{scriptwriter.slug(course['title'] or 'course')[:40]}_m{row['module_index']}_v{row['video_index']}_{vtype}",
                 "title": entry["title"], "course_title": course["title"] or "", "module_title": entry.get("module_title", ""),
                 "video_type": vtype, "remedial_topic": rtopic,
                 "keywords": entry["keywords"], "key_points": entry.get("key_points") or [], "target_seconds": entry["target_seconds"],
                 "learning_objective": entry.get("learning_objective") or "", "sales_angle": entry.get("sales_angle") or "",
                 "visual_plan": entry.get("visual_plan") or ""}
        self.store.update_video(video_id, status="running", error=None)
        passages = await self._passages(course["document_id"], entry, chunks)

        history: List[Dict[str, Any]] = []
        best: Optional[Dict[str, Any]] = None  # a later round can be worse than an earlier one; keep the best
        feedback, video_json, audio_json, notes, used = "", None, None, [], None
        for round_no in range(1, max(1, settings.review_rounds) + 1):
            try:
                video_json, audio_json, notes, used = await scriptwriter.write_script(
                    video, passages, request.get("engine", "llm"), feedback, cat)
            except LLMUnavailable as exc:  # models only: an unusable answer costs a round, then the video fails
                history.append({"gate": "script", "round": round_no, "passed": False, "scores": None,
                                "judge": "not run: no script to review",
                                "issues": [issue("blocker", "model", "script", f"the script model gave no usable script: {exc}",
                                                 "Answer with the JSON scene list only.")],
                                "retrigger": {"from_stage": "script", "scenes": []}})
                self.store.update_video(video_id, attempts=round_no, review=history)
                video_json = audio_json = None
                feedback = ("Your previous answer could not be used as a script. Return only the JSON object with a "
                            "'scenes' list, exactly in the requested shape.")
                continue
            verdict = await reviewer.review_script(video, video_json, audio_json, passages, source_text, round_no, cat)
            history.append(verdict)
            self.store.update_video(video_id, attempts=round_no, review=history, engine=used)
            candidate = {"verdict": verdict, "video_json": video_json, "audio_json": audio_json, "notes": notes}
            if best is None or _rank(verdict) < _rank(best["verdict"]):
                best = candidate
            if verdict["passed"] or (verdict["retrigger"] or {}).get("from_stage") == "plan":
                break
            if used == "template":  # the offline writer is deterministic: another round would change nothing
                break
            feedback = reviewer.feedback_for(verdict)

        if best is None:  # no round gave a script at all
            last, video_json, audio_json = history[-1], None, None
        else:
            last, video_json, audio_json, notes = best["verdict"], best["video_json"], best["audio_json"], best["notes"]
            if last is not history[-1]:
                notes = [*notes, f"Kept the script from review round {last['round']}; later rounds were worse."]
        if blockers(last["issues"]):
            status = "failed"
            error = "Unresolved after review: " + "; ".join(f"{i['where']}: {i['problem']}" for i in blockers(last["issues"])[:5])
        else:
            status, error = ("succeeded" if last["passed"] else "needs_review"), None
        self.store.update_video(video_id, status=status, error=error, video_json=video_json, audio_json=audio_json, notes=notes)
        if status != "failed":
            self._write_files(course, row, video_json, audio_json)
        return self.store.video(video_id)

    def _write_files(self, course: Dict[str, Any], row: Dict[str, Any], video_json, audio_json) -> None: #SAM
        """Save a video's video.json and audio.json in the scripts folder."""
        folder = Path(settings.scripts_dir) / str(course.get("policy_id") or course["document_id"]) / course["id"]
        folder.mkdir(parents=True, exist_ok=True)
        vtype = row.get("video_type") or (row.get("plan_entry") or {}).get("video_type", "regular")
        stem = f"m{row['module_index']}-v{row['video_index']}"
        if vtype == "remedial":
            stem += "-remedial"
        (folder / f"{stem}.video.json").write_text(json.dumps(video_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (folder / f"{stem}.audio.json").write_text(json.dumps(audio_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if row.get("id"):
            (folder / f"{row['id']}.video.json").write_text(json.dumps(video_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            (folder / f"{row['id']}.audio.json").write_text(json.dumps(audio_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    async def rerun_video(self, video_id: str) -> None:
        """An admin asked for one video's script again."""
        row = self.store.video(video_id)
        course = self.store.course(row["course_id"])
        try:
            meta, chunks, structure = await self._document(course["document_id"])
            source_text = "\n".join(p.get("text", "") for p in structure.get("pages") or []) or "\n".join(c["content"] for c in chunks)
            await self._guarded(course["id"], video_id, chunks, source_text)
        except Exception as exc:
            self.store.update_video(video_id, status="failed", error=str(getattr(exc, "detail", exc))[:1000])
