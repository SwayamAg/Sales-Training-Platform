"""Link a monolith policy to its document in pdf-service, uploading the file on first use.

pdf-service ids are content hashes, so re-uploading the same file is harmless and the
link can always be rebuilt; no policy table has to change."""
import re
from typing import Any, Dict, Tuple

from fastapi import HTTPException

from .context import ctx
from .upstreams import call


async def policy_info(policy_id: int) -> Dict[str, Any]:
    """Fetch a policy document's details from the monolith."""
    response = await call(ctx.ups.monolith, "GET", f"/api/internal/policies/{policy_id}", headers=ctx.ups.internal_headers())
    return response.json()


async def ensure_document(policy_id: int) -> Tuple[str, Dict[str, Any]]:
    """Return (pdf-service document id, policy info) for a monolith policy."""
    if not policy_id:
        raise HTTPException(status_code=400, detail="Choose a policy: content is generated from its uploaded document.")
    info = await policy_info(policy_id)
    linked = ctx.links.document_for(policy_id)
    if linked and (await ctx.ups.pdf.get(f"/documents/{linked}")).status_code == 200:
        return linked, info

    try:
        file = await call(ctx.ups.monolith, "GET", f"/api/internal/policies/{policy_id}/file", headers=ctx.ups.internal_headers())
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(status_code=422, detail=f"Policy {policy_id} has no source document on disk to generate from.")
        raise
    match = re.search(r'filename="?([^";]+)"?', file.headers.get("content-disposition", ""))
    filename = match.group(1) if match else f"policy-{policy_id}.pdf"
    uploaded = await call(ctx.ups.pdf, "POST", "/documents/upload",
                          files={"file": (filename, file.content, file.headers.get("content-type", "application/pdf"))},
                          data={"content_name": info["title"], "channel": (info.get("channel") or "HSBC").split(",")[0].strip()})
    document_id = uploaded.json()["document_id"]
    ctx.links.link_document(policy_id, document_id)
    return document_id, info
