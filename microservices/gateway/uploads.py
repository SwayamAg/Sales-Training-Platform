"""Document upload with grounded auto-generation.

The monolith still stores the policy, but its own auto-generation (the hardcoded six
Promise2Protect chapters and ungrounded questions, TO-Debug.md §2.2) is switched off.
When "generate now" is asked for, the gateway instead makes questions with
mcq-gen-service and a video course with video-gen-service's script engine: a plan of
modules and videos from the document, and video.json + audio.json for every video
(Video_Gen.md). Each finished script becomes a "Needs Review" video asset."""
import asyncio
import logging
from typing import Any, Dict, Optional, Set

from fastapi import APIRouter, HTTPException, Request
from starlette.datastructures import UploadFile  # what request.form() returns

from .config import settings
from .context import ctx
from .courses import run_course
from .documents import ensure_document
from .identity import require_admin, user_headers
from .upstreams import call

log = logging.getLogger(__name__)
router = APIRouter()
_running: Set[asyncio.Task] = set()  # keep references so background runs are not garbage-collected

TRUE = {"true", "1", "yes", "on"}


async def auto_generate(policy_id: int, channel: str, headers: Dict[str, str]) -> None:
    detail: Dict[str, Any] = {"questions": None, "modules": [], "errors": []}
    ctx.links.set_auto_run(policy_id, "running", detail)
    try:
        document_id, info = await ensure_document(policy_id)
        try:
            made = (await call(ctx.ups.mcq, "POST", "/questions/generate", headers=headers, json={
                "document_id": document_id, "channel": channel, "count": settings.auto_questions,
                "types": ["MCQ", "TrueFalse", "Scenario"], "difficulty": "Mixed", "engine": "auto",
                "policy_id": policy_id, "policy_title": info["title"]})).json()
            detail["questions"] = {"added": made["added"], "engine_used": made["engine_used"], "warnings": made["warnings"]}
        except HTTPException as exc:
            detail["errors"].append(f"questions: {exc.detail}")

        await run_course(policy_id, document_id, info, channel, detail,
                         on_progress=lambda: ctx.links.set_auto_run(policy_id, "running", detail))
        ctx.links.set_auto_run(policy_id, "done" if detail["modules"] else "failed", detail)
    except Exception as exc:
        detail["errors"].append(str(getattr(exc, "detail", exc)))
        log.exception("Auto-generation failed for policy %s", policy_id)
        ctx.links.set_auto_run(policy_id, "failed", detail)


# The six chapters the monolith gave every upload, whatever the document said (BUG-21, §2.2)
HARDCODED_CHAPTERS = {
    "Life Insurance Need and Product Positioning", "Why Buying Early Matters",
    "Plan Options: Life Secure vs Return of Premium", "Coverage Options and Life Stage Enhancement",
    "Spouse Cover and Family Protection", "Death Benefit, Maturity Benefit and Compliance Disclosure",
}


def is_hardcoded(asset: Dict[str, Any]) -> bool:
    title = (asset.get("title") or "").split(":", 1)[-1].strip()
    return asset.get("asset_type") == "video_package" and title in HARDCODED_CHAPTERS


async def regenerate(policy_id: int, channel: str, max_videos: Optional[int], replaces: list) -> None:
    detail: Dict[str, Any] = {"questions": None, "modules": [], "errors": [], "replaces": replaces}
    ctx.links.set_auto_run(policy_id, "running", detail)
    try:
        document_id, info = await ensure_document(policy_id)
        await run_course(policy_id, document_id, info, channel, detail, max_videos,
                         on_progress=lambda: ctx.links.set_auto_run(policy_id, "running", detail))
        ctx.links.set_auto_run(policy_id, "done" if detail["modules"] else "failed", detail)
    except Exception as exc:
        detail["errors"].append(str(getattr(exc, "detail", exc)))
        log.exception("Module regeneration failed for policy %s", policy_id)
        ctx.links.set_auto_run(policy_id, "failed", detail)


@router.post("/api/admin/policies/{policy_id}/regenerate-modules")
async def regenerate_modules(policy_id: int, request: Request):
    """BUG-21: replace a policy's hardcoded-chapter videos with a course planned from its own document.

    The script engine decides how many videos the document needs; {"modules": n} caps the number of
    videos. Non-destructive: the new videos arrive as "Needs Review" next to the old ones, and the answer
    lists the old assets they replace. An admin approves the new ones and deletes the old ones in
    the Training Videos page, so learners never lose a video in between."""
    await require_admin(request)
    body = await request.json() if await request.body() else {}
    info = (await call(ctx.ups.monolith, "GET", f"/api/internal/policies/{policy_id}", headers=ctx.ups.internal_headers())).json()
    replaces = [a["id"] for a in info.get("assets", []) if is_hardcoded(a)]
    cap = min(int(body["modules"]), 20) if body.get("modules") else None
    channel = (body.get("channel") or info.get("channel") or "HSBC").split(",")[0].strip()
    ctx.links.set_auto_run(policy_id, "queued", {"replaces": replaces})
    task = asyncio.create_task(regenerate(policy_id, channel, cap, replaces))
    _running.add(task)
    task.add_done_callback(_running.discard)
    return {"status": "queued", "modules": cap, "replaces": replaces,
            "status_url": f"/api/admin/auto-generation/{policy_id}"}


@router.post("/api/documents/upload")
async def upload(request: Request):
    identity = await require_admin(request)
    form = await request.form()
    file = form.get("file")
    if not isinstance(file, UploadFile):
        raise HTTPException(status_code=400, detail="Attach a file")
    fields = {k: v for k, v in form.items() if k != "file" and isinstance(v, str)}
    wants_auto = fields.get("auto_generate", "true").strip().lower() in TRUE
    fields["auto_generate"] = "false"  # the monolith's own generation is ungrounded; see module docstring
    created = (await call(ctx.ups.monolith, "POST", "/api/documents/upload",
                          headers=user_headers(request, identity),
                          files={"file": (file.filename, await file.read(), file.content_type or "application/octet-stream")},
                          data=fields)).json()
    policy_id = created.get("policy_id")
    created["auto_generation"] = "off"
    if wants_auto and policy_id:
        ctx.links.set_auto_run(policy_id, "queued", {})
        channel = (fields.get("channel") or "HSBC").split(",")[0].strip()
        task = asyncio.create_task(auto_generate(policy_id, channel, user_headers(request, identity)))
        _running.add(task)
        task.add_done_callback(_running.discard)
        created["auto_generation"] = "queued"
        created["auto_generation_status_url"] = f"/api/admin/auto-generation/{policy_id}"
    return created


@router.get("/api/admin/auto-generation/{policy_id}")
async def auto_generation_status(policy_id: int, request: Request):
    await require_admin(request)
    run = ctx.links.auto_run(policy_id)
    if not run:
        raise HTTPException(status_code=404, detail="No auto-generation has run for this policy")
    return run
