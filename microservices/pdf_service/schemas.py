from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

class DocumentChunk(BaseModel):
    chunk_id: str
    document_id: str
    chunk_index: int
    page_number: int
    section_heading: Optional[str] = "General"
    section_path: List[str] = []  # e.g. ["EPIC 2: Training Content Management", "Key Features"]
    kind: str = "text"  # text | table (a table is one chunk, as Markdown)
    content: str
    token_count: int

class SearchHit(DocumentChunk):
    score: float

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
    summary: Optional[str] = None  # the document's own description of itself, if it has one
    target_customer: Optional[str] = None
    suitability_rules: List[str] = []
    sections: List[str] = []
    chunk_count: int = 0
    created_at: str
    # Embedding index: none | ready | keyword-only (no embedder) | failed
    index_status: Optional[str] = "none"
    index_model: Optional[str] = None
    index_error: Optional[str] = None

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
    mode: str  # the mode actually used: hybrid | dense | keyword
    results: List[SearchHit]
    total_matched: int

class OutlineEntry(BaseModel):
    title: str
    level: int
    page_number: Optional[int] = None

class StructurePage(BaseModel):
    page_number: int
    text: str
    ocr: bool = False

class StructureTable(BaseModel):
    page_number: int
    section_path: List[str] = []
    rows: List[List[str]]
    markdown: str

class StructureImage(BaseModel):
    name: str
    page_number: int
    width: int
    height: int
    url: str

class DocumentStructure(BaseModel):
    """The whole document in reading order, for agents that plan from all of it."""
    document_id: str
    title: Optional[str] = None
    summary: Optional[str] = None
    page_count: int
    outline_source: str  # bookmarks | headings
    outline: List[OutlineEntry]
    sections: List[str]
    pages: List[StructurePage]
    tables: List[StructureTable]
    images: List[StructureImage]
    ocr_pages: List[int] = []

class ReindexRequest(BaseModel):
    document_ids: List[str] = Field(default_factory=list, description="Empty: every stored document")
    reparse: bool = True  # parse the file again (new chunker, tables, outline) before embedding
    embed: bool = True

class ReindexResponse(BaseModel):
    reindexed: List[Dict[str, Any]]
    missing_files: List[str]
    retrieval: Dict[str, Any]

class HealthResponse(BaseModel):
    service: str
    status: str
    ocr_available: bool
    poppler_available: bool
    retrieval: Dict[str, Any] = {}
