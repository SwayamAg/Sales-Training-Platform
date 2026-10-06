from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

class DocumentChunk(BaseModel):
    chunk_id: str
    document_id: str
    chunk_index: int
    page_number: int
    section_heading: Optional[str] = "General"
    content: str
    token_count: int

class DocumentMetadata(BaseModel):
    document_id: str
    filename: str
    relative_path: str
    file_size_bytes: int
    page_count: int
    total_characters: int
    status: str
    title: Optional[str] = None
    product_type: Optional[str] = "Term Insurance"
    category: Optional[str] = "Product Training"
    channel: Optional[str] = "HSBC"
    summary: Optional[str] = None
    target_customer: Optional[str] = None
    suitability_rules: List[str] = []
    sections: List[str] = []
    chunk_count: int = 0
    created_at: str

class DocumentUploadResponse(BaseModel):
    document_id: str
    filename: str
    status: str
    title: str
    page_count: int
    chunk_count: int
    relative_path: str
    file_url: str

class ChunkSearchResponse(BaseModel):
    document_id: str
    query: str
    results: List[DocumentChunk]
    total_matched: int

class HealthResponse(BaseModel):
    service: str
    status: str
    ocr_available: bool
    poppler_available: bool
