import os
from datetime import datetime
from typing import List, Optional
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query, status
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .schemas import (
    DocumentChunk,
    DocumentMetadata,
    DocumentUploadResponse,
    ChunkSearchResponse,
    HealthResponse
)
from .storage import DocumentStorage
from .extractor import (
    check_ocr_dependencies,
    extract_pdf_by_pages,
    extract_structured_metadata
)
from .chunker import create_document_chunks

app = FastAPI(
    title="Sales Training Platform - PDF Ingestion Microservice",
    description="High-performance document ingestion, semantic chunking, and grounded context provider",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health and OCR capability inspection."""
    poppler_ok, tesseract_ok = check_ocr_dependencies()
    return HealthResponse(
        service=settings.service_name,
        status="healthy",
        ocr_available=tesseract_ok,
        poppler_available=poppler_ok
    )


@app.post("/documents/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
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

        # Extract text per page
        pages_data = extract_pdf_by_pages(abs_path)
        total_chars = sum(len(p.get("text", "")) for p in pages_data)

        # Generate structured metadata
        metadata = extract_structured_metadata(
            file.filename, pages_data, custom_name=content_name or ""
        )

        # Generate semantic chunks
        chunks = create_document_chunks(
            document_id=document_id,
            pages_data=pages_data,
            target_tokens=settings.chunk_size_tokens,
            overlap_tokens=settings.chunk_overlap_tokens
        )

        created_at_iso = datetime.utcnow().isoformat() + "Z"

        doc_meta = {
            "document_id": document_id,
            "filename": file.filename,
            "relative_path": rel_path,
            "file_size_bytes": len(file_bytes),
            "page_count": len(pages_data),
            "total_characters": total_chars,
            "status": "ready",
            "title": metadata["title"],
            "product_type": product_type,
            "category": category,
            "channel": channel,
            "summary": metadata["summary"],
            "target_customer": metadata["target_customer"],
            "suitability_rules": metadata["suitability_rules"],
            "sections": metadata["sections"],
            "chunk_count": len(chunks),
            "created_at": created_at_iso
        }

        # Store in database
        DocumentStorage.store_document_metadata(doc_meta, chunks)

        return DocumentUploadResponse(
            document_id=document_id,
            filename=file.filename,
            status="ready",
            title=metadata["title"],
            page_count=len(pages_data),
            chunk_count=len(chunks),
            relative_path=rel_path,
            file_url=f"/documents/{document_id}/file"
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to process and ingest document: {str(exc)}"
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

    full_path = settings.project_root / rel_path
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
async def search_document_chunks(
    document_id: str,
    q: str = Query(..., min_length=2, description="Search terms for chunk matching"),
    limit: int = Query(10, ge=1, le=50, description="Max matching chunks")
):
    """Search chunks within a document for targeted semantic retrieval."""
    doc = DocumentStorage.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")
    
    results = DocumentStorage.search_chunks(document_id=document_id, query=q, limit=limit)
    return ChunkSearchResponse(
        document_id=document_id,
        query=q,
        results=results,
        total_matched=len(results)
    )


@app.delete("/documents/{document_id}")
async def delete_document(document_id: str):
    """Delete a document, its disk file, and associated chunks."""
    deleted = DocumentStorage.delete_document(document_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")
    return {"status": "deleted", "document_id": document_id}
