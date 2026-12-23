"""Routes of the script engine: course plan -> video.json + audio.json per video (Video_Gen.md)."""
import json
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse

from .config import settings
from .contracts import SCHEMA_DIR, catalogue as load_catalogue
from .course_engine import CourseEngine
from .schemas import CourseRequest

router = APIRouter()


def _engine(request: Request) -> CourseEngine:
    """The app's course engine."""
    return request.app.state.courses


def video_summary(v: dict) -> dict:
    """A video script's summary for listings: where it sits in the course, its status and latest review."""
    last = (v.get("review") or [None])[-1] or {}
    plan_entry = v.get("plan_entry") or {}
    vtype = v.get("video_type") or plan_entry.get("video_type", "regular")
    rtopic = v.get("remedial_topic") or plan_entry.get("remedial_topic")
    return {"video_id": v["id"], "course_id": v["course_id"], "module_index": v["module_index"], "video_index": v["video_index"],
            "title": v["title"], "video_type": vtype, "remedial_topic": rtopic,
            "status": v["status"], "attempts": v["attempts"], "engine": v["engine"], "error": v["error"],
            "duration_seconds": ((v.get("video_json") or {}).get("project") or {}).get("duration"),
            "keywords": plan_entry.get("keywords"), "review_passed": last.get("passed"),
            "video_json_url": f"/scripts/{v['id']}/video.json" if v.get("video_json") else None,
            "audio_json_url": f"/scripts/{v['id']}/audio.json" if v.get("audio_json") else None,
            "updated_at": v["updated_at"]}


def course_view(engine: CourseEngine, course: dict) -> dict:
    """A course with its video summaries, as the API returns it."""
    keys = ("id", "document_id", "policy_id", "title", "status", "engine", "request", "plan", "review", "warnings", "error",
            "replans", "created_at", "updated_at")
    return {**{k: course[k] for k in keys}, "videos": [video_summary(v) for v in engine.store.videos(course["id"])]}


@router.post("/courses", status_code=status.HTTP_202_ACCEPTED)
#SAM
async def create_course(payload: CourseRequest, request: Request):
    """Plan a course for the document and script every video. Returns at once; poll the status_url."""
    engine = _engine(request)
    course = engine.store.create_course(payload.document_id, payload.policy_id, payload.policy_title, payload.model_dump())
    engine.spawn(engine.run(course["id"]))
    return {"course_id": course["id"], "status": course["status"], "status_url": f"/courses/{course['id']}"}


@router.get("/courses")
async def list_courses(request: Request, policy_id: Optional[int] = None, document_id: Optional[str] = None,
                       limit: int = Query(20, ge=1, le=200)):
    """List courses, newest first, optionally by policy or document."""
    engine = _engine(request)
    return [course_view(engine, c) for c in engine.store.courses(policy_id, document_id, limit)]


@router.get("/courses/{course_id}")
async def get_course(course_id: str, request: Request):
    """The plan, each video's status and the course review."""
    engine = _engine(request)
    course = engine.store.course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail=f"Course '{course_id}' not found.")
    return course_view(engine, course)


@router.post("/courses/{course_id}/scripts", status_code=status.HTTP_202_ACCEPTED)
async def script_course(course_id: str, request: Request):
    """Write the scripts of a course that was planned with plan_only."""
    engine = _engine(request)
    course = engine.store.course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail=f"Course '{course_id}' not found.")
    if course["status"] != "planned":
        raise HTTPException(status_code=409, detail=f"Only a planned course can be scripted; this one is {course['status']}.")
    engine.store.update_course(course_id, status="scripting")
    engine.spawn(engine.start_scripts(course_id))
    return {"course_id": course_id, "status": "scripting", "status_url": f"/courses/{course_id}"}


@router.get("/scripts")
async def list_scripts(request: Request, course_id: Optional[str] = None, policy_id: Optional[int] = None,
                       video_type: Optional[str] = Query(None, description="Filter by regular or remedial")):
    """Video scripts of a course, or of a policy's latest course."""
    engine = _engine(request)
    if not course_id and policy_id is not None:
        latest = engine.store.courses(policy_id=policy_id, limit=1)
        course_id = latest[0]["id"] if latest else None
    if not course_id:
        raise HTTPException(status_code=400, detail="Give a course_id, or a policy_id that has a course.")
    videos = engine.store.videos(course_id, video_type=video_type)
    return [video_summary(v) for v in videos]


@router.get("/scripts/{video_id}")
async def get_script(video_id: str, request: Request):
    """One video's two files, its plan entry and every review round."""
    v = _engine(request).store.video(video_id)
    if not v:
        raise HTTPException(status_code=404, detail=f"Script '{video_id}' not found.")
    return {**video_summary(v), "plan_entry": v["plan_entry"], "video_json": v["video_json"], "audio_json": v["audio_json"],
            "review": v["review"], "notes": v["notes"]}


@router.get("/scripts/{video_id}/{name}")
async def get_script_file(video_id: str, name: Literal["video.json", "audio.json"], request: Request):
    """The file itself, exactly as the rendering pipeline consumes it."""
    v = _engine(request).store.video(video_id)
    body = (v or {}).get("video_json" if name == "video.json" else "audio_json")
    if not body or v["status"] == "failed":
        raise HTTPException(status_code=404, detail=f"No usable {name} for '{video_id}'.")
    return JSONResponse(body)


@router.post("/scripts/{video_id}/regenerate", status_code=status.HTTP_202_ACCEPTED)
async def regenerate_script(video_id: str, request: Request):
    """Write one video's script again (after a catalogue change, or when an admin rejects it)."""
    engine = _engine(request)
    if not engine.store.video(video_id):
        raise HTTPException(status_code=404, detail=f"Script '{video_id}' not found.")
    engine.store.update_video(video_id, status="pending")
    engine.spawn(engine.rerun_video(video_id))
    return {"video_id": video_id, "status": "pending", "status_url": f"/scripts/{video_id}"}


@router.get("/contracts/{name}")
async def get_contract(name: Literal["video-spec", "audio-script", "catalogue"]):
    """The JSON Schemas of the two outputs, and the catalogue the scripts are written against."""
    if name == "catalogue":
        return load_catalogue(settings.catalogue_path)
    file = SCHEMA_DIR / ("video_spec.v1.schema.json" if name == "video-spec" else "audio_script.v1.schema.json")
    return JSONResponse(json.loads(file.read_text(encoding="utf-8")))
