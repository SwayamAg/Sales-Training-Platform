"""Video routes, now served by video-gen-service.

The monolith still stores learning assets, so the gateway creates them through its
internal routes and copies each finished render's result back (sync_renders)."""
import asyncio
import logging
from typing import Any, Dict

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
    policy_id: int
    topic: str = Field(min_length=3)
    instructions: str = ""
    channel: str | None = None
    voice: str = "indian"
    render_video: bool = True


async def _queue_render(asset_id: int, package: Dict[str, Any]) -> Dict[str, Any]:
    job = (await call(ctx.ups.video, "POST", "/videos/render", json={"package": package, "asset_id": asset_id})).json()
    ctx.links.track_render(job["job_id"], asset_id)
    await call(ctx.ups.monolith, "PATCH", f"/api/internal/assets/{asset_id}/package", headers=ctx.ups.internal_headers(),
               json={"fields": {"render_status": "Processing", "audio_status": "Processing", "render_job_id": job["job_id"]}})
    return job


async def queue_script_render(asset_id: int, video_spec: Dict[str, Any]) -> Dict[str, Any]:
    """Draw a script's video.json with the vector animation engine; the MP4 becomes the asset's preview."""
    job = (await call(ctx.ups.video, "POST", "/videos/render-script",
                      json={"video_spec": video_spec, "asset_id": asset_id})).json()
    ctx.links.track_render(job["job_id"], asset_id)
    await call(ctx.ups.monolith, "PATCH", f"/api/internal/assets/{asset_id}/package", headers=ctx.ups.internal_headers(),
               json={"fields": {"render_status": "Processing", "audio_status": "Processing", "render_job_id": job["job_id"]}})
    return job


async def create_module(policy_id: int, topic: str, instructions: str, channel: str | None, voice: str,
                        render: bool) -> Dict[str, Any]:
    """Draft a grounded module in video-gen-service, store it as monolith assets, optionally queue its video."""
    document_id, info = await ensure_document(policy_id)
    channel = channel or (info.get("channel") or "HSBC").split(",")[0].strip()
    drafted = (await call(ctx.ups.video, "POST", "/scripts/generate", json={
        "document_id": document_id, "topic": topic, "instructions": instructions, "voice": voice,
        "channel": channel, "policy_title": info["title"], "engine": "auto", "render": False})).json()
    module, package = drafted["module"], drafted["package"]
    notes = {"key_features": module["talking_points"] or module["key_takeaways"], "objections": module["objections"],
             "quick_pitch": module["summary_notes"], "target_customer": info.get("target_customer")}
    created = (await call(ctx.ups.monolith, "POST", "/api/internal/assets/modules", headers=ctx.ups.internal_headers(),
                          json={"policy_id": policy_id, "title": module["title"], "package": package,
                                "trainer_script": drafted["trainer_script"], "notes": notes})).json()
    job = await _queue_render(created["video_asset_id"], package) if render else None
    return {
        "video_asset_id": created["video_asset_id"], "script_asset_id": created["script_asset_id"],
        "title": module["title"], "objective": module["objective"], "script": module["script"],
        "talking_points": module["talking_points"], "key_takeaways": module["key_takeaways"],
        "summary_notes": module["summary_notes"], "render_status": "Processing" if job else "Not Rendered",
        "job_id": job["job_id"] if job else None,
        "engine_used": drafted["engine_used"], "warnings": drafted["warnings"],
    }


@router.post("/api/content/module")
async def content_module(payload: ModuleRequest, request: Request):
    await require_admin(request)
    return await create_module(payload.policy_id, payload.topic, payload.instructions, payload.channel,
                               payload.voice, payload.render_video)


@router.post("/api/assets/{asset_id}/render-video")
async def render_video(asset_id: int, request: Request):
    """Queue a re-render; returns at once (the monolith used to block ~90 s here)."""
    await require_admin(request)
    asset = (await call(ctx.ups.monolith, "GET", f"/api/internal/assets/{asset_id}", headers=ctx.ups.internal_headers())).json()
    if asset["asset_type"] != "video_package" or not isinstance(asset["body"], dict):
        raise HTTPException(status_code=400, detail="Only video packages can be rendered")
    if asset["body"].get("format") == "video_script_v1":
        job = await queue_script_render(asset_id, asset["body"]["video_spec"])
    else:
        job = await _queue_render(asset_id, asset["body"])
    return {"preview_video_url": f"/generated/{job['output_name']}", "render_status": "Processing",
            "audio_status": "Processing", "job_id": job["job_id"]}


@router.get("/generated/{name}")
async def generated_media(name: str, request: Request):
    """Rendered MP4s come from video-gen-service; anything else is still the monolith's."""
    if name.lower().endswith(".mp4"):
        return await forward(request, ctx.ups.video, f"/videos/{name}")
    return await forward(request, ctx.ups.monolith)


# ── Copy finished renders back into the monolith's assets ────────────────────
def _result_fields(job: Dict[str, Any]) -> Dict[str, Any]:
    if job["status"] == "succeeded":
        result = job["result"]
        return {k: result[k] for k in ("preview_video_url", "render_status", "audio_status", "duration_seconds",
                                       "estimated_minutes", "narrated_scenes") if k in result}
    if job["status"] == "failed":
        return {"render_status": "Preview Failed", "audio_status": "Not Rendered", "render_error": job.get("error")}
    return {"render_status": "Not Rendered", "audio_status": "Not Rendered"}  # cancelled


async def sync_renders() -> int:
    synced = 0
    for job_id, asset_id in ctx.links.pending_renders():
        response = await ctx.ups.video.get(f"/jobs/{job_id}")
        if response.status_code == 404:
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


async def render_sync_loop() -> None:
    while True:
        try:
            await sync_renders()
        except Exception as exc:  # an upstream being down must not kill the loop
            log.warning("Render result sync failed: %s", getattr(exc, "detail", exc))
        await asyncio.sleep(settings.render_poll_seconds)
