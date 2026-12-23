"""Video routes, now served by video-gen-service.

The monolith still stores learning assets, so the gateway creates them through its
internal routes and copies each finished render's result back (sync_renders)."""
import asyncio
import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .config import settings
from .context import ctx
from .documents import ensure_document
from .identity import require_admin
from .proxy import forward
from .upstreams import call

log = logging.getLogger(__name__)
router = APIRouter()


class ModuleRequest(BaseModel):
    """Request body for creating a video module about a topic from a policy document."""
    policy_id: int
    topic: str = Field(min_length=3)
    instructions: str = ""
    channel: str | None = None
    voice: str = "indian"
    render_video: bool = True


async def _queue_render(asset_id: int, package: Dict[str, Any]) -> Dict[str, Any]:
    """Ask video-gen-service to render an asset's package, and mark the asset as Processing."""
    job = (await call(ctx.ups.video, "POST", "/videos/render", json={"package": package, "asset_id": asset_id})).json()
    ctx.links.track_render(job["job_id"], asset_id)
    await call(ctx.ups.monolith, "PATCH", f"/api/internal/assets/{asset_id}/package", headers=ctx.ups.internal_headers(),
               json={"fields": {"render_status": "Processing", "audio_status": "Processing", "render_job_id": job["job_id"]}})
    return job


async def queue_script_render(asset_id: int, video_spec: Dict[str, Any], voice: Optional[str] = None) -> Dict[str, Any]:
    """Draw a script's video.json with the vector animation engine; the MP4 becomes the asset's preview."""
    job = (await call(ctx.ups.video, "POST", "/videos/render-script",
                      json={"video_spec": video_spec, "asset_id": asset_id, "narrator_voice": voice})).json()
    ctx.links.track_render(job["job_id"], asset_id)
    await call(ctx.ups.monolith, "PATCH", f"/api/internal/assets/{asset_id}/package", headers=ctx.ups.internal_headers(),
               json={"fields": {"render_status": "Processing", "audio_status": "Processing", "render_job_id": job["job_id"]}})
    return job


async def create_module(policy_id: int, topic: str, instructions: str, channel: str | None, voice: str,
                        render: bool) -> Dict[str, Any]:
    """Plan and generate grounded animated course videos using the vector animation engine."""
    from .uploads import regenerate, _running
    document_id, info = await ensure_document(policy_id)
    channel = channel or info.get("channel") or "HSBC"
    ctx.links.set_auto_run(policy_id, "queued", {})
    run = ctx.links.auto_run(policy_id)
    if run and run["status"] in ("queued", "running"):
        raise HTTPException(status_code=409, detail="Videos are already generating for this product. Wait for that run to finish.")
    focus = "\n".join(x for x in (topic.strip(), instructions.strip()) if x)[:1500]
    task = asyncio.create_task(regenerate(policy_id, channel, max_videos=None, replaces=[], focus=focus, voice=voice, render=render))
    _running.add(task)
    task.add_done_callback(_running.discard)
    return {
        "status": "queued",
        "policy_id": policy_id,
        "document_id": document_id,
        "title": info.get("title", "Course Videos"),
        "render_status": "Processing",
        "engine_used": "vector-anim-engine",
        "status_url": f"/api/admin/auto-generation/{policy_id}",
        "message": "Animated course generation queued with vector animation engine (multiple short videos).",
    }


@router.post("/api/content/module")
async def content_module(payload: ModuleRequest, request: Request):
    """Create a video module from a policy document (admins only)."""
    await require_admin(request)
    return await create_module(payload.policy_id, payload.topic, payload.instructions, payload.channel,
                               payload.voice, payload.render_video)


@router.post("/api/assets/{asset_id}/render-video")
async def render_video(asset_id: int, request: Request): #SAM
    """Queue a re-render using the vector animation engine."""
    await require_admin(request)
    asset = (await call(ctx.ups.monolith, "GET", f"/api/internal/assets/{asset_id}", headers=ctx.ups.internal_headers())).json()
    if asset["asset_type"] != "video_package" or not isinstance(asset["body"], dict):
        raise HTTPException(status_code=400, detail="Only video packages can be rendered")
    body = asset["body"]
    if body.get("format") == "video_script_v1" or "video_spec" in body:
        job = await queue_script_render(asset_id, body["video_spec"], body.get("narrator_voice"))
    else:
        raise HTTPException(
            status_code=400,
            detail="Cannot render: this video was generated with the legacy slide engine. Please regenerate the course using the Animation Engine."
        )
    return {"preview_video_url": f"/generated/{job['output_name']}", "render_status": "Processing",
            "audio_status": "Processing", "job_id": job["job_id"]}


@router.post("/api/assets/{asset_id}/stop-render")
async def stop_render(asset_id: int, request: Request): #SAM
    """Stop this video's render, queued or under way (the admin's Stop button). The script is kept;
    Render video starts it again."""
    await require_admin(request)
    asset = (await call(ctx.ups.monolith, "GET", f"/api/internal/assets/{asset_id}", headers=ctx.ups.internal_headers())).json()
    body = asset["body"] if isinstance(asset.get("body"), dict) else {}
    job_ids = [body["render_job_id"]] if body.get("render_job_id") else []
    for active in ("running", "queued"):  # and any other render still pending for this asset
        jobs = (await call(ctx.ups.video, "GET", "/jobs", params={"asset_id": asset_id, "status": active})).json()
        job_ids += [j["id"] for j in jobs if j["id"] not in job_ids]
    stopped = 0
    for job_id in job_ids:
        response = await ctx.ups.video.post(f"/jobs/{job_id}/cancel")
        if response.status_code == 200:
            stopped += 1
            ctx.links.mark_synced(job_id)
    if not stopped:
        raise HTTPException(status_code=409, detail="This video is not rendering, so there is nothing to stop.")
    fields = {"render_status": "Not Rendered", "audio_status": "Not Rendered", "render_error": STOPPED_NOTE}
    await call(ctx.ups.monolith, "PATCH", f"/api/internal/assets/{asset_id}/package", headers=ctx.ups.internal_headers(),
               json={"fields": fields})
    return {"ok": True, "stopped": stopped, **fields}


STOPPED_NOTE = "Rendering was stopped by an admin."


@router.get("/generated/{name}")
async def generated_media(name: str, request: Request): #SAM
    """Rendered MP4s come from video-gen-service; anything else is still the monolith's."""
    if name.lower().endswith(".mp4"):
        return await forward(request, ctx.ups.video, f"/videos/{name}")
    return await forward(request, ctx.ups.monolith)


# ── Copy finished renders back into the monolith's assets ────────────────────
def _result_fields(job: Dict[str, Any]) -> Dict[str, Any]:
    """Turn a finished render job into the asset fields to save (succeeded, failed or stopped)."""
    if job["status"] == "succeeded":
        result = job["result"]
        return {**{k: result[k] for k in ("preview_video_url", "render_status", "audio_status", "duration_seconds",
                                          "estimated_minutes", "narrated_scenes") if k in result},
                "render_error": None}  # clear the error of an earlier failed render
    if job["status"] == "failed":
        return {"render_status": "Preview Failed", "audio_status": "Not Rendered", "render_error": job.get("error")}
    return {"render_status": "Not Rendered", "audio_status": "Not Rendered", "render_error": STOPPED_NOTE}  # cancelled (Stop)


async def sync_renders() -> int:
    # FUTURE: polled on a timer. video-service could call the gateway back when a job ends instead, or
    # write the MP4 link itself if the asset tables move out of the monolith.
    """Copy the results of finished render jobs onto their assets in the monolith.

    Returns how many jobs were copied. A job the video service no longer knows is marked failed.
    """
    synced = 0
    for job_id, asset_id in ctx.links.pending_renders():
        response = await ctx.ups.video.get(f"/jobs/{job_id}")
        if response.status_code == 404:  # the job is gone (the video service lost it): don't leave it "Processing"
            await call(ctx.ups.monolith, "PATCH", f"/api/internal/assets/{asset_id}/package", headers=ctx.ups.internal_headers(),
                       json={"fields": {"render_status": "Preview Failed", "audio_status": "Not Rendered",
                                        "render_error": "The render job was lost (the video service restarted). Re-render it."}})
            ctx.links.mark_synced(job_id)
            continue
        job = response.json()
        if job["status"] in ("queued", "running"):
            continue
        await call(ctx.ups.monolith, "PATCH", f"/api/internal/assets/{asset_id}/package",
                   headers=ctx.ups.internal_headers(), json={"fields": _result_fields(job)})
        ctx.links.mark_synced(job_id)
        synced += 1
    return synced


async def render_sync_loop() -> None: #SAM
    """Run sync_renders every few seconds for as long as the gateway is up."""
    while True:
        try:
            await sync_renders()
        except Exception as exc:  # an upstream being down must not kill the loop
            log.warning("Render result sync failed: %s", getattr(exc, "detail", exc))
        await asyncio.sleep(settings.render_poll_seconds)
