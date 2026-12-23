"""video-gen-service (port 8004): writes lesson scripts from documents and renders them into videos.

Only other services call it, with the service token.
"""
import re
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Literal, Optional

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..common.service_auth import require_service_token
from ..grounding import llm
from ..grounding.retrieval import PdfServiceClient, UpstreamError
from . import agent_llm
from .config import settings
from .course_engine import CourseEngine
from .course_routes import router as course_router
from .course_store import CourseStore
from .jobs import JobStore
from .legacy import legacy_output_name, rerender_legacy
from .media import ffmpeg_exe
from .schemas import (
    HealthResponse,
    Job,
    LegacyRerenderRequest,
    LegacyRerenderResponse,
    RenderAccepted,
    RenderRequest,
    RenderScriptRequest,
    ScriptRequest,
    ScriptResponse,
)
from .remedial import video_spec_for, write_lesson
from .scripts import NotGrounded, build_package, generate_module, trainer_script
from .validator import validate
from .worker import RenderWorker

VIDEO_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.mp4$")

# Tests point this at pdf-service in-process (httpx.ASGITransport) instead of the network.
pdf_transport = None


def _store() -> JobStore:
    """The render job store."""
    return JobStore(settings.db_path)


def _pdf() -> PdfServiceClient:
    """A client for pdf-service."""
    return PdfServiceClient(settings.pdf_service_url, settings.pdf_service_timeout, pdf_transport)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the render worker and resume unfinished courses; stop both on shutdown."""
    store = _store()
    store.init()
    app.state.worker = RenderWorker(store, settings)
    app.state.worker.start()
    courses = CourseStore(settings.db_path)
    courses.init()
    app.state.courses = CourseEngine(courses, _pdf)
    app.state.courses.resume()
    yield
    await app.state.courses.stop()
    await app.state.worker.stop()


app = FastAPI(
    title="Sales Training Platform - Video Generation Microservice",
    description="Video course scripts (video.json + audio.json per video) planned from a document, plus the older "
                "queued MP4 slide rendering",
    version="1.0.0",
    lifespan=lifespan,
)

# Behind the gateway: no browser calls this service, so no CORS; callers need the service token (SEC-13)
require_service_token(app)
app.include_router(course_router)


def _accepted(job: dict, reused: bool = False) -> RenderAccepted:
    """The answer to a render request for this job."""
    return RenderAccepted(job_id=job["id"], status=job["status"], status_url=f"/jobs/{job['id']}",
                          output_name=job["output_name"], video_url=f"/videos/{job['output_name']}",
                          reused_existing_job=reused)


def _enqueue(request: Request, package: dict, asset_id: Optional[int], output_name: Optional[str]) -> RenderAccepted:
    """Queue a render, or return the job already rendering the same file."""
    name = output_name or (legacy_output_name(asset_id) if asset_id is not None else None)
    store = _store()
    existing = store.active_for_output(name) if name else None
    if existing:  # a render of this file is already queued or running: don't do the work twice
        return _accepted(existing, reused=True)
    job = store.create(package, name, asset_id)
    request.app.state.worker.wake()
    return _accepted(job)


@app.get("/health", response_model=HealthResponse)
async def health_check(request: Request):
    """Service health, ffmpeg availability, queue counts and upstream reachability."""
    try:
        ffmpeg_ok = bool(ffmpeg_exe())
    except Exception:
        ffmpeg_ok = False
    return HealthResponse(
        service=settings.service_name,
        status="healthy",
        ffmpeg_available=ffmpeg_ok,
        tts_engines=list(settings.tts_engines),
        worker_running=request.app.state.worker.running,
        jobs=_store().counts(),
        pdf_service_reachable=await _pdf().healthy(),
        llm_enabled=settings.llm_enabled,
        agents={role: agent_llm.describe(role) for role in agent_llm.ROLES},
    )


@app.post("/videos/render", response_model=RenderAccepted, status_code=status.HTTP_202_ACCEPTED)
async def render_video(payload: RenderRequest, request: Request):
    """Queue a video package for rendering. Returns at once; poll the status_url."""
    return _enqueue(request, payload.package.model_dump(), payload.asset_id, payload.output_name)


@app.post("/videos/render-script", response_model=RenderAccepted, status_code=status.HTTP_202_ACCEPTED)
async def render_script_video(payload: RenderScriptRequest, request: Request): #SAM
    """Queue a script's video.json for the vector animation engine. Returns at once; poll the status_url."""
    problems = [i for i in validate(payload.video_spec, _audio_stub(payload.video_spec)) if i["severity"] == "blocker"
                and i["rule"] in ("schema", "timeline", "animation", "catalogue")]
    if problems:
        raise HTTPException(status_code=422, detail="The video.json cannot be rendered: " +
                            "; ".join(f"{i['where']}: {i['problem']}" for i in problems[:5]))
    package = {"format": "video_script_v1", "title": payload.video_spec["project"]["title"],
               "video_spec": payload.video_spec, "scenes": payload.video_spec["scenes"]}
    if payload.narrator_voice:
        package["narrator_voice"] = payload.narrator_voice
    return _enqueue(request, package, payload.asset_id, payload.output_name)


class RemedialRequest(BaseModel):
    """One attempt's mistakes (assessment-engine's /attempts/{id}/mistakes, plus names) -> a personal lesson."""
    brief: Dict[str, Any]
    engine: Literal["auto", "llm", "template"] = "auto"
    render: bool = True
    narrator_voice: Optional[str] = Field(None, max_length=60)


@app.post("/remedial/lessons")
async def remedial_lesson(payload: RemedialRequest, request: Request):
    """Write a remedial lesson from where the learner went wrong and queue its video. The lesson text
    comes back at once; the video's job can be polled at /jobs/{job_id}."""
    try:
        lesson, scenes, used = await write_lesson(payload.brief, payload.engine)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except agent_llm.LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"AI model error: {exc}")
    video_spec, notes = video_spec_for(lesson, scenes)
    problems = [i for i in validate(video_spec, _audio_stub(video_spec)) if i["severity"] == "blocker"
                and i["rule"] in ("schema", "timeline", "animation", "catalogue")]
    if problems:
        raise HTTPException(status_code=500, detail="The remedial video could not be built: " +
                            "; ".join(f"{i['where']}: {i['problem']}" for i in problems[:5]))
    accepted = None
    if payload.render:
        package = {"format": "video_script_v1", "title": video_spec["project"]["title"], "video_spec": video_spec,
                   "scenes": video_spec["scenes"]}
        if payload.narrator_voice:
            package["narrator_voice"] = payload.narrator_voice
        output = f"remedial-attempt-{int(payload.brief.get('attempt_id') or 0)}.mp4"
        accepted = _enqueue(request, package, None, output)
    return {"lesson": lesson, "engine_used": used, "notes": notes, "render": accepted}


def _audio_stub(spec: dict) -> dict:
    """A matching audio.json so the validator can check a video.json on its own."""
    segments = (spec.get("narration") or {}).get("segments") or []
    project = spec.get("project") or {}
    return {"version": "1.0",
            "lesson": {"id": project.get("id", "x"), "title": project.get("title", ""), "target_duration": project.get("duration", 1)},
            "narration": {"voice": {}, "segments": [{"id": s.get("id"), "scene_id": sc.get("id"), "text": s.get("text", ""),
                                                     "purpose": "render", "visual_cues": [], "estimated_duration": s.get("duration", 1)}
                                                    for s, sc in zip(segments, spec.get("scenes") or [])],
                          "total_estimated_duration": project.get("duration", 1)}}


@app.get("/jobs", response_model=List[Job])
async def list_jobs(status_: Optional[Literal["queued", "running", "succeeded", "failed", "cancelled"]] = Query(None, alias="status"),
                    asset_id: Optional[int] = None, limit: int = Query(50, ge=1, le=500)):
    """List render jobs, optionally by status or asset."""
    return _store().list(status_, asset_id, limit)


@app.get("/jobs/{job_id}", response_model=Job)
async def get_job(job_id: str): #SAM
    """Render status and progress; the result carries the video URL, duration and narration report."""
    job = _store().get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return job


@app.post("/jobs/{job_id}/cancel", response_model=Job)
async def cancel_job(job_id: str):
    """Stop a queued or running render (404 if unknown, 409 if it has already ended)."""
    store = _store()
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    if not store.cancel(job_id):
        raise HTTPException(status_code=409, detail=f"Only queued or running renders can be stopped; this one is {job['status']}.")
    return store.get(job_id)


@app.get("/videos/{name}")
async def get_video(name: str): #SAM
    """Stream a rendered MP4 (the gateway maps the monolith's /generated/* here)."""
    path = next((d / name for d in settings.media_dirs if (d / name).is_file()), None) if VIDEO_NAME.match(name) else None
    if path is None:
        raise HTTPException(status_code=404, detail=f"Video '{name}' has not been rendered.")
    return FileResponse(str(path), media_type="video/mp4", filename=name)


@app.post("/scripts/generate", response_model=ScriptResponse)
async def generate_script(payload: ScriptRequest, request: Request):
    """Draft a training module grounded in a pdf-service document; optionally queue its video."""
    try:
        meta, chunks = await _pdf().fetch_document(payload.document_id)
    except UpstreamError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    try:
        module, engine_used, warnings = await generate_module(payload, meta, chunks)
    except NotGrounded as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except llm.LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"AI model error: {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"AI draft rejected: {exc}")
    doc_title = payload.policy_title or meta.get("title") or "this policy"
    package = build_package(module, doc_title, payload)
    accepted = None
    if payload.render:
        package["render_status"] = package["audio_status"] = "Processing"
        accepted = _enqueue(request, package, payload.asset_id, None)
    return ScriptResponse(document_id=payload.document_id, engine_used=engine_used, warnings=warnings,
                          module=module, trainer_script=trainer_script(module), package=package, render=accepted)


@app.post("/admin/rerender-legacy", response_model=LegacyRerenderResponse)
async def rerender_legacy_videos(payload: LegacyRerenderRequest, request: Request):
    """Queue renders for the monolith's video assets whose MP4 is missing (training.db is only read)."""
    try:
        report = rerender_legacy(settings.legacy_db_path, settings.media_dirs, _store(), payload.asset_ids,
                                 payload.only_missing, payload.dry_run)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    request.app.state.worker.wake()
    return report
