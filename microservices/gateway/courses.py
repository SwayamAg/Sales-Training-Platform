"""Video courses for a policy, from video-gen-service's script engine (Video_Gen.md, "Current scope").

The engine plans the course and writes video.json + audio.json for every video. As each video's
script is ready, the gateway stores it as a monolith 'video_package' asset ("Needs Review") with
a trainer-script asset beside it, so admins review it in Training Videos as before. There is no
MP4 yet: render_status is "Script Ready" until the rendering pipeline delivers one."""
import asyncio
import time
from typing import Any, Callable, Dict, List, Optional

from fastapi import HTTPException

from .config import settings
from .context import ctx
from .upstreams import call
from .videos import queue_script_render

SCRIPT_FORMAT = "video_script_v1"
TERMINAL = ("done", "failed", "planned")
UNREACHABLE_GRACE_SECONDS = 90


def _package(course: Dict[str, Any], video: Dict[str, Any], script: Dict[str, Any], policy_title: str) -> Dict[str, Any]:
    """Build the video package the monolith stores for one video of a course."""
    spec, audio = script["video_json"], script["audio_json"]
    narration = [s["text"] for s in audio["narration"]["segments"]]
    seconds = spec["project"]["duration"]
    review = (script.get("review") or [{}])[-1]
    return {
        "format": SCRIPT_FORMAT,
        "title": spec["project"]["title"],
        "module_title": script["plan_entry"].get("module_title"),
        "module_index": video["module_index"],
        "video_index": video["video_index"],
        "course_id": course["id"],
        "video_id": video["video_id"],
        "video_type": video.get("video_type") or script.get("video_type") or script["plan_entry"].get("video_type", "regular"),
        "remedial_topic": video.get("remedial_topic") or script.get("remedial_topic") or script["plan_entry"].get("remedial_topic"),
        "policy_title": policy_title,
        "keywords": video["keywords"],
        "learning_objective": next((m.get("objective") for m in course["plan"]["modules"]
                                    if m["index"] == video["module_index"]), ""),
        "video_spec": spec,
        "audio_script": audio,
        "review": {"passed": review.get("passed"), "rounds": len(script.get("review") or []),
                   "issues": [i for i in review.get("issues", []) if i["severity"] != "minor"][:20],
                   "notes": [i["problem"] for i in review.get("issues", []) if i["severity"] == "minor"][:20]},
        "full_script": " ".join(narration),
        "duration_seconds": seconds,
        "estimated_minutes": max(1, round(seconds / 60)),
        "render_status": "Script Ready",
        "audio_status": "Script Ready",
        "script_status": video["status"],
    }


def _trainer_script(video: Dict[str, Any], script: Dict[str, Any]) -> str:
    """Write a Markdown trainer script: the narration and what is on screen, scene by scene."""
    spec, audio = script["video_json"], script["audio_json"]
    lines = [f"# {spec['project']['title']}", "", f"**Keywords:** {', '.join(video['keywords'])}",
             f"**Length:** {spec['project']['duration']:g} s", "", "## Narration and screen, scene by scene"]
    for seg, scene in zip(audio["narration"]["segments"], spec["scenes"]):
        shown = ", ".join(str(e.get("text") or e.get("label") or e.get("asset") or e["id"]) for e in scene["elements"])
        lines += [f"**{scene['id']}** ({scene['duration']:g} s) - {seg['text']}", f"  - On screen: {shown}"]
    return "\n".join(lines) + "\n"


async def _store_video(policy_id: int, policy_title: str, course: Dict[str, Any], video: Dict[str, Any],
                       voice: Optional[str] = None) -> int:
    """Save one course video as a learning asset in the monolith and return the asset id."""
    script = (await call(ctx.ups.video, "GET", f"/scripts/{video['video_id']}")).json()
    title = f"{script['plan_entry'].get('module_title') or 'Module'} · Video {video['video_index']}: {video['title']}"
    notes = {"key_features": video["keywords"], "objections": [], "quick_pitch": "", "course_id": course["id"],
             "video_id": video["video_id"]}
    created = (await call(ctx.ups.monolith, "POST", "/api/internal/assets/modules", headers=ctx.ups.internal_headers(),
                          json={"policy_id": policy_id, "title": title,
                                "package": {**_package(course, video, script, policy_title), "narrator_voice": voice},
                                "trainer_script": _trainer_script(video, script), "notes": notes})).json()
    return created["video_asset_id"]


async def run_course(policy_id: int, document_id: str, info: Dict[str, Any], channel: str, detail: Dict[str, Any],
                     max_videos: Optional[int] = None, on_progress: Optional[Callable[[], None]] = None,
                     focus: str = "", voice: Optional[str] = None, render: bool = True) -> None:
    """Start a course for the policy's document and store each finished script as an asset. Fills detail.
    focus: the admin's topic and instructions for the planner; voice: the narration voice; render: draw MP4s."""
    started = (await call(ctx.ups.video, "POST", "/courses", json={
        "document_id": document_id, "policy_id": policy_id, "policy_title": info["title"], "channel": channel,
        "engine": settings.course_engine, "max_videos": max_videos, "focus": focus})).json()
    detail["course_id"] = started["course_id"]
    detail["stage"] = "planning"
    detail["message"] = "Analyzing document structure and planning course modules..."
    detail["progress_percent"] = 10
    detail["planned_videos"] = []
    if on_progress:
        on_progress()

    stored: Dict[str, int] = {}
    deadline = time.monotonic() + settings.course_timeout_seconds
    misses = 0  # status checks in a row that could not reach video-gen-service
    while True:
        # A busy machine (renders + the local model) can drop one request; the course carries on in
        # video-gen-service, so retry for about a minute instead of abandoning the finished scripts.
        try:
            course = (await call(ctx.ups.video, "GET", f"/courses/{started['course_id']}")).json()
            misses = 0
        # FUTURE: the gateway polls video-service every render_poll_seconds. A webhook from video-service
        # when a course or video changes state would remove the polling and the 502 grace logic below.
        except HTTPException as exc:
            misses += 1
            if exc.status_code != 502 or misses * settings.render_poll_seconds >= UNREACHABLE_GRACE_SECONDS:
                raise
            await asyncio.sleep(settings.render_poll_seconds)
            continue
        detail["stage"] = course["status"]
        detail["course_status"] = course["status"]
        detail["plan_title"] = course.get("title") or info["title"]
        videos = course.get("videos") or []
        detail["planned_videos"] = [{
            "video_id": v["video_id"],
            "title": v["title"],
            "status": v["status"],
            "module_index": v.get("module_index", 1),
            "video_index": v.get("video_index", 1),
            "duration_seconds": v.get("duration_seconds"),
            "error": v.get("error"),
        } for v in videos]

        for video in videos:
            if video["status"] in ("succeeded", "needs_review") and video["video_id"] not in stored:
                try:
                    asset_id = stored[video["video_id"]] = await _store_video(policy_id, info["title"], course, video, voice)
                except HTTPException as exc:
                    if exc.status_code != 502:
                        raise
                    continue  # not stored yet: the next status check tries again
                entry = {"video_id": video["video_id"], "module": video["module_index"], "video": video["video_index"],
                         "title": video["title"], "status": video["status"], "video_asset_id": asset_id,
                         "render_status": "Queued"}
                if settings.render_scripts and render:  # the vector animation engine draws it; the MP4 becomes the preview
                    try:
                        script = (await call(ctx.ups.video, "GET", f"/scripts/{video['video_id']}")).json()
                        job = await queue_script_render(asset_id, script["video_json"], voice)
                        entry["render_job_id"] = job["job_id"]
                        entry["render_status"] = "Processing"
                    except Exception as exc:
                        detail["errors"].append(f"render of '{video['title']}': {getattr(exc, 'detail', exc)}")
                detail["modules"].append(entry)

        # Check render job status for queued/processing videos
        for m in detail["modules"]:
            if m.get("render_job_id") and m.get("render_status") not in ("succeeded", "failed"):
                try:
                    job_resp = (await call(ctx.ups.video, "GET", f"/jobs/{m['render_job_id']}")).json()
                    m["render_status"] = job_resp.get("status", m["render_status"])
                    m["render_progress"] = job_resp.get("progress", {})
                    if job_resp.get("status") == "succeeded":
                        m["preview_video_url"] = f"/generated/{job_resp['output_name']}"
                except Exception:
                    pass

        # Calculate progress percent & message
        total_vids = len(videos)
        done_vids = sum(1 for v in videos if v["status"] in ("succeeded", "needs_review"))
        if course["status"] == "planning":
            detail["progress_percent"] = 15
            detail["message"] = "Planning modules and topics from the document..."
        elif course["status"] == "scripting":
            ratio = done_vids / max(1, total_vids)
            detail["progress_percent"] = 20 + int(ratio * 55)
            detail["message"] = f"Scripting video {min(done_vids + 1, total_vids)} of {total_vids} (generating video.json & audio.json)..."
        elif course["status"] == "reviewing":
            detail["progress_percent"] = 80
            detail["message"] = "Reviewing grounded scripts and rendering animated previews..."
        elif course["status"] == "done":
            detail["progress_percent"] = 100
            detail["message"] = f"Course complete! {len(detail['modules'])} animated videos generated."
        elif course["status"] == "failed":
            detail["progress_percent"] = 100
            detail["message"] = "Course generation failed."

        if on_progress:
            on_progress()

        if course["status"] in TERMINAL:
            break
        if time.monotonic() > deadline:
            detail["errors"].append(f"course {course['id']} was still {course['status']} after "
                                    f"{settings.course_timeout_seconds:g} s; finished scripts were stored")
            break
        await asyncio.sleep(settings.render_poll_seconds)
    failed: List[str] = [f"video '{v['title']}': {v['error']}" for v in course["videos"] if v["status"] == "failed"]
    detail["errors"] += failed
    if course["status"] == "failed" and course.get("error"):
        detail["errors"].append(f"course: {course['error']}")
    detail["course_status"] = course["status"]
    detail["course_review_passed"] = (course.get("review") or {}).get("passed")
