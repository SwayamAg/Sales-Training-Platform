"""pdf-service client and keyword ranking of document chunks, shared by the generation services."""
import math
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

import httpx

from ..common.service_auth import internal_headers

STOPWORDS = set("""a an the and or of to in on for with by as at from is are be will shall this that these those
it its your you we our any all if not no can may per under such than then there their them which who whom
policy plan""".split())


class UpstreamError(Exception):
    """An error from pdf-service, with the status code to pass on."""
    def __init__(self, status_code: int, detail: str):
        """Keep the status code and message."""
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class PdfServiceClient:
    """Reads documents and chunks from pdf-service.

    `transport` lets tests run pdf-service in-process (httpx.ASGITransport)."""

    def __init__(self, base_url: str, timeout: float = 10.0, transport: Optional[httpx.AsyncBaseTransport] = None):
        """Set where pdf-service is and how long to wait for it."""
        self.base_url = base_url
        self.timeout = timeout
        self.transport = transport

    def _client(self) -> httpx.AsyncClient:
        """An HTTP client for pdf-service that sends the service token."""
        return httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout, transport=self.transport,
                                 headers=internal_headers())  # pdf-service needs the service token (SEC-13)

    async def fetch_document(self, document_id: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """Return (metadata, chunks) for a document, de-duplicated by content."""
        try:
            async with self._client() as client:
                meta = await client.get(f"/documents/{document_id}")
                if meta.status_code == 404:
                    raise UpstreamError(404, f"Document '{document_id}' not found in pdf-service.")
                meta.raise_for_status()
                chunks = await client.get(f"/documents/{document_id}/chunks", params={"limit": 500})
                chunks.raise_for_status()
        except httpx.HTTPError as exc:
            raise UpstreamError(502, f"pdf-service is unreachable at {self.base_url}: {exc}") from exc
        # Documents ingested before the chunker de-duplicated repeated pages can still carry copies
        seen, unique = set(), []
        for chunk in chunks.json():
            key = " ".join(chunk["content"].split())
            if key not in seen:
                seen.add(key)
                unique.append(chunk)
        return meta.json(), unique

    async def fetch_structure(self, document_id: str) -> Dict[str, Any]:
        """The whole document in reading order (pages, outline, sections, tables) for agents that plan from all of it."""
        try:
            async with self._client() as client:
                found = await client.get(f"/documents/{document_id}/structure")
        except httpx.HTTPError as exc:
            raise UpstreamError(502, f"pdf-service is unreachable at {self.base_url}: {exc}") from exc
        if found.status_code in (404, 409):
            raise UpstreamError(found.status_code, found.json().get("detail", "No structure for this document."))
        if found.status_code != 200:
            raise UpstreamError(502, f"pdf-service structure failed with {found.status_code}")
        return found.json()

    async def search(self, document_id: str, query: str, limit: int = 6, timeout: float = 60.0) -> List[Dict[str, Any]]:
        """pdf-service's hybrid search (keyword + embeddings, reranked). The first search after
        pdf-service starts can wait for its models to load, hence the longer timeout."""
        try:
            async with self._client() as client:
                found = await client.get(f"/documents/{document_id}/search", params={"q": query, "limit": limit},
                                         timeout=timeout)
                found.raise_for_status()
        except httpx.HTTPError as exc:
            raise UpstreamError(502, f"pdf-service search failed: {exc}") from exc
        return found.json()["results"]

    async def relevant_passages(self, document_id: str, chunks: List[Dict[str, Any]], query: str,
                                fallback_order: List[Dict[str, Any]], max_passages: int,
                                passage_chars: int) -> List[Dict[str, Any]]:
        """select_passages, ranked by pdf-service's search when there is a query; local keyword
        ranking if the search is unavailable."""
        if query.strip():
            try:
                hits = await self.search(document_id, query[:500], max_passages)
            except UpstreamError:
                hits = []
            if hits:
                return [{**c, "content": trim_passage(c["content"], query, passage_chars)} for c in hits[:max_passages]]
        return select_passages(chunks, query, fallback_order, max_passages, passage_chars)

    async def healthy(self) -> bool:
        """True when pdf-service answers its health check within 2 seconds."""
        try:
            async with self._client() as client:
                return (await client.get("/health", timeout=2.0)).status_code == 200
        except httpx.HTTPError:
            return False


def tokenize(text: str) -> List[str]:
    """The lower-case words of a text, without short words and stopwords."""
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2 and t not in STOPWORDS]


def rank_chunks(chunks: List[Dict[str, Any]], query: str) -> List[Tuple[float, Dict[str, Any]]]:
    """TF-IDF keyword score of each chunk against the query, best first."""
    terms = set(tokenize(query))
    if not terms:
        return [(0.0, c) for c in chunks]
    docs = [Counter(tokenize(c["content"] + " " + (c.get("section_heading") or ""))) for c in chunks]
    n = len(chunks)
    idf = {t: math.log(1 + n / (1 + sum(1 for d in docs if t in d))) for t in terms}
    scored = [(sum(math.log(1 + d[t]) * idf[t] for t in terms if t in d), c) for d, c in zip(docs, chunks)]
    return sorted(scored, key=lambda pair: pair[0], reverse=True)


def trim_passage(text: str, query: str, max_chars: int) -> str:
    """Cut a long chunk down to the window of lines that best matches the query."""
    if len(text) <= max_chars:
        return text
    lines = text.split("\n")
    terms = set(tokenize(query))
    best_start, best_score = 0, -1.0
    for start in range(len(lines)):
        size, score = 0, 0.0
        for line in lines[start:]:
            if size + len(line) > max_chars:
                break
            size += len(line) + 1
            score += sum(1 for t in tokenize(line) if t in terms)
        if score > best_score:
            best_start, best_score = start, score
    out, size = [], 0
    for line in lines[best_start:]:
        if size + len(line) > max_chars:
            break
        out.append(line)
        size += len(line) + 1
    return "\n".join(out)


def select_passages(chunks: List[Dict[str, Any]], query: str, fallback_order: List[Dict[str, Any]],
                    max_passages: int, passage_chars: int) -> List[Dict[str, Any]]:
    """Pick up to max_passages chunks for a prompt.

    With a query (topics / instructions) chunks are ranked by relevance; without one the
    caller's fallback order is used (e.g. chunks richest in policy facts first)."""
    ranked = [c for score, c in rank_chunks(chunks, query) if score > 0] if query.strip() else []
    ordered = ranked or fallback_order or chunks
    return [{**c, "content": trim_passage(c["content"], query, passage_chars)} for c in ordered[:max_passages]]
