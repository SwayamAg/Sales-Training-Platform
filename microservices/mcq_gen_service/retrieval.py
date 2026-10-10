"""This service's handle on pdf-service, configured from settings (see microservices/grounding)."""
from typing import Any, Dict, List, Optional, Tuple

import httpx

from ..grounding import retrieval as grounding
from ..grounding.retrieval import UpstreamError, tokenize  # noqa: F401  (re-exported)
from .config import settings

# Tests point this at pdf-service in-process (httpx.ASGITransport) instead of the network.
_transport: Optional[httpx.AsyncBaseTransport] = None


def set_transport(transport: Optional[httpx.AsyncBaseTransport]) -> None:
    global _transport
    _transport = transport


def _client() -> grounding.PdfServiceClient:
    return grounding.PdfServiceClient(settings.pdf_service_url, settings.pdf_service_timeout, _transport)


async def fetch_document(document_id: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    return await _client().fetch_document(document_id)


async def pdf_service_healthy() -> bool:
    return await _client().healthy()


def select_passages(chunks: List[Dict[str, Any]], query: str, fallback_order: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return grounding.select_passages(chunks, query, fallback_order, settings.max_passages, settings.passage_chars)


async def relevant_passages(document_id: str, chunks: List[Dict[str, Any]], query: str,
                            fallback_order: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return await _client().relevant_passages(document_id, chunks, query, fallback_order,
                                             settings.max_passages, settings.passage_chars)
