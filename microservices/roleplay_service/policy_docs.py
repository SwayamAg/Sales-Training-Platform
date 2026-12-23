"""The policy brochure behind a practice lead, read from pdf-service.

A lead is practised on one product: its own policy_id when an admin set one, else the policy its
cached sales guidance recommends, else the only live policy. That policy's brochure is found in
pdf-service by title (the gateway uploads it under the policy's title), or indexed there by this
service from the monolith's copy of the file, so the learner's claims can be checked against the
same hybrid index (BM25 + Qwen3 embeddings + bge reranker) the question bank uses."""
import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from ..common.service_auth import internal_headers
from ..grounding.facts import Fact, extract_facts
from . import monolith
from .config import settings
from .models import Lead, PolicyDocument

log = logging.getLogger(__name__)

# Tests point this at pdf-service in-process
transport: Optional[httpx.AsyncBaseTransport] = None


class DocumentsUnavailable(Exception):
    """Raised when the policy brochure cannot be fetched from pdf-service."""
    pass


@dataclass
class Grounding:
    """What the scorecard grades product claims against."""
    policy_id: Optional[int] = None
    policy_title: str = ""
    document_id: str = ""
    chunks: List[Dict[str, Any]] = field(default_factory=list)
    facts: List[Fact] = field(default_factory=list)
    reason: str = ""  # why there is no document, when there is none

    @property
    def available(self) -> bool:
        """True when a brochure was found for the call."""
        return bool(self.document_id)


def _client(timeout: float = 30.0) -> httpx.AsyncClient:
    """An HTTP client for pdf-service that sends the service token."""
    return httpx.AsyncClient(base_url=settings.pdf_service_url, timeout=timeout, transport=transport,
                             headers=internal_headers())


async def policies() -> List[Dict[str, Any]]:
    """Every policy from the monolith ([] if it cannot be reached)."""
    try:
        return (await monolith.client().call("GET", "/api/internal/policies")).json()
    except Exception as exc:  # HTTPException from the client, or anything below it
        log.warning("Policies unavailable: %s", getattr(exc, "detail", exc))
        return []


def _recommended_title(lead: Lead) -> Optional[str]:
    """The first product recommended in a lead's cached guidance, or None."""
    try:
        guidance = json.loads(lead.ai_guidance or "null")
        recs = (guidance or {}).get("recommended_policies") or []
        return recs[0].get("product") if recs and isinstance(recs[0], dict) else None
    except (ValueError, AttributeError):
        return None


async def policy_for(lead: Lead) -> Optional[Dict[str, Any]]:
    """The policy a lead's call is about: the lead's own policy, else the one its guidance recommends."""
    live = await policies()
    by_id = {p["id"]: p for p in live}
    if lead.policy_id and lead.policy_id in by_id:
        return by_id[lead.policy_id]
    title = _recommended_title(lead)
    match = next((p for p in live if title and p["title"].strip().lower() == title.strip().lower()), None)
    if match:
        return match
    return live[0] if len(live) == 1 else None


def _norm(title: str) -> str:
    """Lower-case a title and collapse its spaces, for comparing titles."""
    return re.sub(r"\s+", " ", (title or "").strip().lower())


async def document_for(db: Session, policy: Dict[str, Any]) -> str:
    """The pdf-service document id of a policy's brochure, indexing it there if needed."""
    async with _client() as client:
        cached = db.get(PolicyDocument, policy["id"])
        if cached and (await client.get(f"/documents/{cached.document_id}")).status_code == 200:
            return cached.document_id
        listing = await client.get("/documents")
        listing.raise_for_status()
        docs = [d for d in listing.json() if _norm(d.get("title")) == _norm(policy["title"])]
        if docs:
            document_id = max(docs, key=lambda d: d.get("chunk_count") or 0)["document_id"]
        else:
            # Not indexed yet (the gateway indexes on generation): index the policy's own file
            file = await monolith.client().call("GET", f"/api/internal/policies/{policy['id']}/file")
            match = re.search(r'filename="?([^";]+)"?', file.headers.get("content-disposition", ""))
            uploaded = await client.post("/documents/upload", timeout=300.0, data={
                "content_name": policy["title"], "channel": (policy.get("channel") or "HSBC").split(",")[0].strip()},
                files={"file": (match.group(1) if match else f"policy-{policy['id']}.pdf", file.content,
                                file.headers.get("content-type", "application/pdf"))})
            uploaded.raise_for_status()
            document_id = uploaded.json()["document_id"]
    if cached:
        cached.document_id, cached.title = document_id, policy["title"]
    else:
        db.add(PolicyDocument(policy_id=policy["id"], document_id=document_id, title=policy["title"]))
    db.commit()
    return document_id


_chunk_cache: Dict[str, List[Dict[str, Any]]] = {}


async def _chunks(document_id: str) -> List[Dict[str, Any]]:
    """A document's chunks from pdf-service, without duplicates, cached in memory."""
    if document_id not in _chunk_cache:
        async with _client() as client:
            found = await client.get(f"/documents/{document_id}/chunks", params={"limit": 500})
            found.raise_for_status()
        seen, unique = set(), []
        for chunk in found.json():
            key = " ".join(chunk["content"].split())
            if key not in seen:
                seen.add(key)
                unique.append(chunk)
        _chunk_cache[document_id] = unique
    return _chunk_cache[document_id]


def forget_documents() -> None:
    """Clear the cached document chunks."""
    _chunk_cache.clear()


async def grounding_for(db: Session, lead: Lead) -> Grounding:
    """The lead's product and its brochure; an empty Grounding (with the reason) when there is none."""
    policy = await policy_for(lead)
    if not policy:
        return Grounding(reason="No product is set for this lead, so product claims could not be checked "
                                "against a brochure (an admin can set one when assigning the lead).")
    return await grounding_for_policy(db, policy)


async def policy_for_scenario(policy_id: Optional[int]) -> Optional[Dict[str, Any]]:
    """A Roleplay-section scenario's product: the one chosen for the session, else the newest uploaded policy."""
    live = await policies()
    if policy_id:
        return next((p for p in live if p["id"] == policy_id), None)
    return max(live, key=lambda p: p["id"]) if live else None


async def grounding_for_scenario(db: Session, policy_id: Optional[int]) -> Grounding:
    """The brochure grounding for a monolith roleplay scenario's policy."""
    policy = await policy_for_scenario(policy_id)
    if not policy:
        return Grounding(reason="No policy brochure has been uploaded yet, so product claims could not be checked "
                                "(an admin can upload one under Create Content).")
    return await grounding_for_policy(db, policy)


async def grounding_for_policy(db: Session, policy: Dict[str, Any]) -> Grounding:
    """The brochure grounding for a policy: its document, chunks and facts.

    If the brochure cannot be fetched, the result says why instead.
    """
    try:
        document_id = await document_for(db, policy)
        chunks = await _chunks(document_id)
    except Exception as exc:
        log.warning("Brochure for policy %s unavailable: %s", policy["id"], getattr(exc, "detail", exc))
        return Grounding(policy_id=policy["id"], policy_title=policy["title"],
                         reason=f"The brochure for {policy['title']} could not be read from pdf-service.")
    return Grounding(policy_id=policy["id"], policy_title=policy["title"], document_id=document_id,
                     chunks=chunks, facts=extract_facts(chunks))


async def search(document_id: str, query: str, limit: int = 3, mode: str = "hybrid",
                 timeout: Optional[float] = None) -> Dict[str, Any]:
    """{'mode': hybrid|dense|keyword, 'results': [chunk + score]} from pdf-service's search."""
    async with _client(timeout or settings.pdf_search_timeout) as client:
        found = await client.get(f"/documents/{document_id}/search",
                                 params={"q": query[:500], "limit": limit, "mode": mode})
        found.raise_for_status()
    body = found.json()
    return {"mode": body.get("mode", mode), "results": body.get("results", [])}


async def search_many(document_id: str, queries: List[str], limit: int = 3,
                      mode: Optional[str] = None) -> List[Dict[str, Any]]:
    """One search per query, one at a time (parallel reranking on a CPU only makes every search slower).

    Hybrid searches share a time budget; once it is spent, or one times out, the remaining queries use
    the same index in keyword (BM25) mode, and each result says which mode answered it. A failed
    search gives no passages for that query, not an error."""
    mode = mode or settings.pdf_search_mode
    loop = asyncio.get_running_loop()
    deadline = loop.time() + settings.pdf_hybrid_budget
    out: List[Dict[str, Any]] = []
    for q in queries:
        use = mode
        left = deadline - loop.time()
        if mode != "keyword" and left <= 1:
            use = "keyword"
        try:
            out.append(await search(document_id, q, limit, use, timeout=left if use != "keyword" else None))
            continue
        except httpx.TimeoutException:
            log.warning("pdf-service %s search timed out; keyword search for the rest of this call", use)
            deadline = loop.time()
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("pdf-service search failed for %r: %r", q[:60], exc)
            if use == "keyword":
                out.append({"mode": "unavailable", "results": []})
                continue
        try:
            out.append(await search(document_id, q, limit, "keyword"))
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("pdf-service keyword search failed for %r: %r", q[:60], exc)
            out.append({"mode": "unavailable", "results": []})
    return out
