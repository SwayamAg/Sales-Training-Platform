"""Request and response models for pdf-service."""
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

class DocumentChunk(BaseModel):
    """A piece of a document, with its page and section."""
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
    """A chunk found by a search, with its score."""
    score: float

class DocumentMetadata(BaseModel):
    """A stored document's details."""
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
    """The result of uploading a document."""
    document_id: str
    filename: str
    status: str
    title: str
    page_count: int
    chunk_count: int
    relative_path: str
    file_url: str

class ChunkSearchResponse(BaseModel):
    """Search results for a query on one document."""
    document_id: str
    query: str
    mode: str  # the mode actually used: hybrid | dense | keyword
    results: List[SearchHit]
    total_matched: int

class OutlineEntry(BaseModel):
    """One heading in a document's outline."""
    title: str
    level: int
    page_number: Optional[int] = None

class StructurePage(BaseModel):
    """The text of one page (and whether it came from OCR)."""
    page_number: int
    text: str
    ocr: bool = False

class StructureTable(BaseModel):
    """A table found in a document, as rows and as Markdown."""
    page_number: int
    section_path: List[str] = []
    rows: List[List[str]]
    markdown: str

class StructureImage(BaseModel):
    """An image found in a document, with the URL it is served at."""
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
    """Which documents to reindex, and whether to parse and/or embed them again."""
    document_ids: List[str] = Field(default_factory=list, description="Empty: every stored document")
    reparse: bool = True  # parse the file again (new chunker, tables, outline) before embedding
    embed: bool = True

class ReindexResponse(BaseModel):
    """The result of a reindex."""
    reindexed: List[Dict[str, Any]]
    missing_files: List[str]
    retrieval: Dict[str, Any]

class HealthResponse(BaseModel):
    """Health check: OCR tools and the retrieval models' status."""
    service: str
    status: str
    ocr_available: bool
    poppler_available: bool
    retrieval: Dict[str, Any] = {}
