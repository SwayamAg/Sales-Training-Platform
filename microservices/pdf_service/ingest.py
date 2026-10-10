"""Parse a stored file into pages, outline, tables, images, metadata and section-aware chunks."""
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from .chunker import create_document_chunks, document_sections
from .config import settings
from .extractor import (
    extract_images,
    extract_outline,
    extract_pdf_by_pages,
    extract_structured_metadata,
    extract_tables,
    pdf_info_title,
)
from .storage import DocumentStorage, images_dir


def ingest(document_id: str, path: Path, relative_path: str, filename: str, fields: Dict[str, Any]) -> Dict[str, Any]:
    """Parse the file and store everything about it (replacing any earlier parse). Returns the metadata.

    `fields` carries the admin's form values: content_name, category, channel, product_type."""
    pages = extract_pdf_by_pages(path, settings.max_pages, settings.ocr_min_chars)
    outline = extract_outline(path)
    tables = extract_tables(path, settings.max_pages)
    images = extract_images(path, images_dir(document_id), settings.min_image_px)

    metadata = extract_structured_metadata(filename, pages, custom_name=fields.get("content_name") or "",
                                           info_title=pdf_info_title(path))
    metadata["sections"] = document_sections(pages, outline, metadata["title"])
    chunks = create_document_chunks(document_id, pages, settings.chunk_size_tokens, settings.chunk_overlap_tokens,
                                    outline=outline, tables=tables, title=metadata["title"])

    meta = {
        "document_id": document_id,
        "filename": filename,
        "relative_path": relative_path,
        "file_size_bytes": path.stat().st_size,
        "page_count": len(pages),
        "total_characters": sum(len(p.get("text", "")) for p in pages),
        "status": "ready",
        "title": metadata["title"],
        "product_type": fields.get("product_type") or "Term Insurance",
        "category": fields.get("category") or "Product Training",
        "channel": fields.get("channel") or "HSBC",
        "summary": metadata["summary"],
        "target_customer": metadata["target_customer"],
        "suitability_rules": metadata["suitability_rules"],
        "sections": metadata["sections"],
        "chunk_count": len(chunks),
        "created_at": fields.get("created_at") or datetime.utcnow().isoformat() + "Z",
    }
    structure = {
        "pages": pages,
        "outline": outline,
        "outline_source": "bookmarks" if outline else "headings",
        "sections": metadata["sections"],
        "tables": tables,
        "images": images,
        "ocr_pages": [p["page_number"] for p in pages if p.get("ocr")],
    }
    DocumentStorage.store_document_metadata(meta, chunks, structure)
    return meta
