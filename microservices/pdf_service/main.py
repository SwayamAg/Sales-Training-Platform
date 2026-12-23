"""pdf-service (port 8002): upload, extract, chunk and search policy documents.

Only other services call it, with the service token.
"""
import os
import re
from contextlib import asynccontextmanager
from typing import List, Literal, Optional
from pathlib import Path
from fastapi import BackgroundTasks, FastAPI, UploadFile, File, Form, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse

from ..common.service_auth import require_service_token
from .config import settings
from .schemas import (
    DocumentChunk,
    DocumentMetadata,
    DocumentStructure,
    DocumentUploadResponse,
    ChunkSearchResponse,
    HealthResponse,
    ReindexRequest,
    ReindexResponse,
)
from .storage import DocumentStorage, images_dir, resolve_file
from .extractor import IMAGE_NAME, check_ocr_dependencies
from .ingest import ingest
from . import retriever


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load the retrieval models at startup when preloading is on."""
    if settings.preload_models:
        retriever.preload()
    yield


app = FastAPI(
    title="Sales Training Platform - PDF Ingestion Microservice",
    description="Document ingestion, section-aware chunking, tables and outline, and hybrid (keyword + embedding) retrieval",
    version="2.0.0",
    lifespan=lifespan,
)

# Behind the gateway: no browser calls this service, so no CORS; callers need the service token (SEC-13)
require_service_token(app)


def _document_or_404(document_id: str) -> dict:
    """Return a stored document's metadata (404 if not found)."""
    doc = DocumentStorage.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")
    return doc


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health and OCR capability inspection."""
    poppler_ok, tesseract_ok = check_ocr_dependencies()
    return HealthResponse(
        service=settings.service_name,
        status="healthy",
        ocr_available=tesseract_ok,
        poppler_available=poppler_ok,
        retrieval=retriever.backends.status(),
    )


@app.post("/documents/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    content_name: Optional[str] = Form(""),
    category: Optional[str] = Form("Product Training"),
    channel: Optional[str] = Form("HSBC"),
    product_type: Optional[str] = Form("Term Insurance")
):
    """
    Ingest a document, extract text cleanly page-by-page, generate semantic chunks,
    and store in relative uploads directory with sqlite persistence.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Uploaded file must have a filename.")

    ext = Path(file.filename).suffix.lower()
    if ext not in settings.allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{ext}'. Allowed: {settings.allowed_extensions}"
        )

    file_bytes = await file.read()
    size_mb = len(file_bytes) / (1024 * 1024)
    if size_mb > settings.max_file_size_mb:
        raise HTTPException(
            status_code=400,
            detail=f"File exceeds maximum allowed size of {settings.max_file_size_mb} MB"
        )

    try:
        # Save to relative uploads directory
        document_id, abs_path, rel_path = DocumentStorage.save_file_to_uploads(
            file.filename, file_bytes
        )
        meta = await run_in_threadpool(ingest, document_id, abs_path, rel_path, file.filename, {
            "content_name": content_name, "category": category, "channel": channel, "product_type": product_type})
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to process and ingest document: {str(exc)}"
        )
    # Embedding runs after the answer: until it is done, search answers in keyword mode
    background.add_task(retriever.index_document, document_id)
    return DocumentUploadResponse(
        document_id=document_id,
        filename=file.filename,
        status="ready",
        title=meta["title"],
        page_count=meta["page_count"],
        chunk_count=meta["chunk_count"],
        relative_path=rel_path,
        file_url=f"/documents/{document_id}/file"
    )


@app.get("/documents", response_model=List[DocumentMetadata])
async def list_documents():
    """List all ingested documents and their metadata."""
    docs = DocumentStorage.list_documents()
    return docs


@app.get("/documents/{document_id}", response_model=DocumentMetadata)
async def get_document(document_id: str):
    """Retrieve metadata and suitability parameters for a document."""
    doc = DocumentStorage.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")
    return doc


@app.get("/documents/{document_id}/file")
async def get_document_file(document_id: str):
    """Stream the original document file with reliable relative path resolution."""
    doc = DocumentStorage.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")

    rel_path = doc.get("relative_path")
    if not rel_path:
        raise HTTPException(status_code=404, detail="File path not configured for this document.")

    full_path = resolve_file(rel_path)
    if not full_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"File not found on disk at resolved path '{rel_path}'."
        )

    ext = full_path.suffix.lower()
    media_type = "application/pdf" if ext == ".pdf" else "application/octet-stream"
    return FileResponse(
        path=str(full_path),
        media_type=media_type,
        filename=doc["filename"]
    )


@app.get("/documents/{document_id}/chunks", response_model=List[DocumentChunk])
async def get_document_chunks(
    document_id: str,
    page: Optional[int] = Query(None, description="Filter chunks by 1-indexed page number"),
    limit: int = Query(100, ge=1, le=500, description="Max chunks to return")
):
    """Retrieve semantic text chunks for context grounding and prompt engineering."""
    doc = DocumentStorage.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")
    chunks = DocumentStorage.get_chunks(document_id=document_id, limit=limit, page=page)
    return chunks


@app.get("/documents/{document_id}/search", response_model=ChunkSearchResponse)
def search_document_chunks(
    document_id: str,
    q: str = Query(..., min_length=2, description="What to look for, in plain words"),
    limit: int = Query(10, ge=1, le=50, description="Max matching chunks"),
    mode: Literal["hybrid", "keyword", "dense"] = Query("hybrid", description="hybrid = keyword + embeddings, reranked"),
):
    """Best chunks for a question: BM25 keyword and embedding search fused, then reranked by a cross-encoder.
    Without an embedding index the answer is keyword-only; `mode` in the response says which was used."""
    _document_or_404(document_id)
    results, used = retriever.search(document_id, q, limit, mode)
    return ChunkSearchResponse(document_id=document_id, query=q, mode=used, results=results,
                               total_matched=len(results))


@app.get("/documents/{document_id}/structure", response_model=DocumentStructure)
async def get_document_structure(document_id: str):
    """The whole document in reading order (pages, outline, tables, images) for agents that plan from all of it."""
    doc = _document_or_404(document_id)
    body = DocumentStorage.get_structure(document_id)
    if body is None:
        raise HTTPException(status_code=409, detail="This document was stored before structures existed; "
                                                    "POST /admin/reindex to parse it again.")
    images = [{**img, "url": f"/documents/{document_id}/images/{img['name']}"} for img in body.get("images", [])]
    return DocumentStructure(document_id=document_id, title=doc.get("title"), summary=doc.get("summary"),
                             page_count=doc["page_count"], **{**body, "images": images})


@app.get("/documents/{document_id}/images/{name}")
async def get_document_image(document_id: str, name: str):
    """A picture extracted from the document (for reference frames in generated videos)."""
    _document_or_404(document_id)
    path = images_dir(document_id) / name
    if not IMAGE_NAME.match(name) or not path.is_file():
        raise HTTPException(status_code=404, detail=f"Image '{name}' not found.")
    return FileResponse(str(path), media_type="image/png" if name.endswith(".png") else "image/jpeg")


@app.post("/admin/reindex", response_model=ReindexResponse)
def reindex(payload: ReindexRequest):
    """Parse stored documents again and/or re-embed them (after a parser or embedding-model change)."""
    docs = ([d for d in (DocumentStorage.get_document(i) for i in payload.document_ids) if d]
            if payload.document_ids else DocumentStorage.list_documents())
    done, missing = [], []
    for doc in docs:
        if payload.reparse:
            path = resolve_file(doc["relative_path"])
            if not path.exists():
                missing.append(doc["document_id"])
                continue
            ingest(doc["document_id"], path, doc["relative_path"], doc["filename"], {
                "content_name": doc.get("title"), "category": doc.get("category"), "channel": doc.get("channel"),
                "product_type": doc.get("product_type"), "created_at": doc.get("created_at")})
        outcome = retriever.index_document(doc["document_id"]) if payload.embed else {"document_id": doc["document_id"],
                                                                                         "status": "parsed"}
        done.append(outcome)
    return ReindexResponse(reindexed=done, missing_files=missing, retrieval=retriever.backends.status())


@app.delete("/documents/{document_id}")
async def delete_document(document_id: str):
    """Delete a document, its disk file, and associated chunks."""
    deleted = DocumentStorage.delete_document(document_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")
    return {"status": "deleted", "document_id": document_id}
