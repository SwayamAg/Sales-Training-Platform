"""Document upload with grounded auto-generation.

The monolith still stores the policy, but its own auto-generation (the hardcoded six
Promise2Protect chapters and ungrounded questions, TO-Debug.md §2.2) is switched off.
When "generate now" is asked for, the gateway instead makes questions with
mcq-gen-service and video modules for the document's own topics with video-gen-service."""
import asyncio
import logging
from typing import Any, Dict, Set

from fastapi import APIRouter, HTTPException, Request
from starlette.datastructures import UploadFile  # what request.form() returns

from .config import settings
from .context import ctx
from .documents import ensure_document
from .identity import require_admin, user_headers
from .upstreams import call
from .videos import create_module

log = logging.getLogger(__name__)
router = APIRouter()
_running: Set[asyncio.Task] = set()  # keep references so background runs are not garbage-collected

TRUE = {"true", "1", "yes", "on"}


async def auto_generate(policy_id: int, channel: str, voice: str, headers: Dict[str, str]) -> None:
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

        topics = (await call(ctx.ups.mcq, "GET", f"/documents/{document_id}/topics")).json()
        concepts = sorted(topics["concepts"], key=lambda c: c["fact_count"], reverse=True)
        for concept in concepts[:settings.auto_video_modules]:
            try:
                module = await create_module(policy_id, concept["topic"], "", channel, voice, render=True)
                detail["modules"].append({"topic": concept["topic"], "video_asset_id": module["video_asset_id"],
                                          "job_id": module["job_id"], "engine_used": module["engine_used"]})
            except HTTPException as exc:
                detail["errors"].append(f"module '{concept['topic']}': {exc.detail}")
        if not concepts:
            detail["errors"].append("no policy topics with facts were found, so no video modules were made")
        ctx.links.set_auto_run(policy_id, "done", detail)
    except Exception as exc:
        detail["errors"].append(str(getattr(exc, "detail", exc)))
        log.exception("Auto-generation failed for policy %s", policy_id)
        ctx.links.set_auto_run(policy_id, "failed", detail)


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
                          headers={"Authorization": request.headers.get("authorization", "")},
                          files={"file": (file.filename, await file.read(), file.content_type or "application/octet-stream")},
                          data=fields)).json()
    policy_id = created.get("policy_id")
    created["auto_generation"] = "off"
    if wants_auto and policy_id:
        ctx.links.set_auto_run(policy_id, "queued", {})
        channel = (fields.get("channel") or "HSBC").split(",")[0].strip()
        task = asyncio.create_task(auto_generate(policy_id, channel, fields.get("voice") or "indian",
                                                 user_headers(request, identity)))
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
