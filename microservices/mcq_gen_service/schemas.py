from typing import Optional, List, Literal
from pydantic import BaseModel, Field, field_validator

# Vocabulary matches the monolith and frontend ("Needs Review", Easy/Medium/Hard)
# so the API gateway can pass responses through unchanged.
QuestionType = Literal["MCQ", "TrueFalse", "FillBlank", "Scenario", "Short Answer"]
GeneratableType = Literal["MCQ", "TrueFalse", "FillBlank", "Scenario"]
Status = Literal["Needs Review", "Approved", "Rejected"]
Difficulty = Literal["Easy", "Medium", "Hard"]


def _normalize_status(value):
    # The PostgreSQL DDL in TO-Debug.md uses 'Pending'; accept it as an alias.
    return "Needs Review" if isinstance(value, str) and value.strip().lower() in ("pending", "needs review") else value


class Question(BaseModel):
    id: str
    legacy_qid: Optional[str] = None
    document_id: Optional[str] = None
    policy_id: Optional[int] = None
    policy_title: Optional[str] = None
    channel: str
    topic: str
    question_type: QuestionType
    prompt: str
    options: List[str] = []
    answer: str
    correct_index: Optional[int] = None
    rubric: List[str] = []
    ideal_answer: Optional[str] = None
    explanation: Optional[str] = None
    difficulty: Difficulty
    marks: int
    status: Status
    source: str
    source_chunk_id: Optional[str] = None
    page_number: Optional[int] = None
    citation_text: Optional[str] = None
    created_by: Optional[str] = None
    created_at: str
    updated_at: str


class QuestionCreate(BaseModel):
    question_type: QuestionType
    prompt: str = Field(min_length=5)
    options: List[str] = []
    answer: str = ""
    rubric: List[str] = []
    ideal_answer: Optional[str] = None
    explanation: Optional[str] = None
    topic: str = "General"
    difficulty: Difficulty = "Medium"
    marks: Optional[int] = Field(None, ge=1, le=20)
    channel: str = "All"
    document_id: Optional[str] = None
    policy_id: Optional[int] = None
    policy_title: Optional[str] = None
    status: Status = "Approved"  # hand-written questions are approved on entry, as in the monolith

    _status = field_validator("status", mode="before")(_normalize_status)


class QuestionUpdate(BaseModel):
    prompt: Optional[str] = Field(None, min_length=5)
    options: Optional[List[str]] = None
    answer: Optional[str] = None
    rubric: Optional[List[str]] = None
    ideal_answer: Optional[str] = None
    explanation: Optional[str] = None
    topic: Optional[str] = None
    difficulty: Optional[Difficulty] = None
    marks: Optional[int] = Field(None, ge=1, le=20)
    channel: Optional[str] = None
    status: Optional[Status] = None

    _status = field_validator("status", mode="before")(_normalize_status)


class StatusUpdate(BaseModel):
    status: Status

    _status = field_validator("status", mode="before")(_normalize_status)


class BulkUpdateRequest(BaseModel):
    ids: List[str] = Field(min_length=1)
    status: Optional[Status] = None
    channel: Optional[str] = None

    _status = field_validator("status", mode="before")(_normalize_status)


class BulkDeleteRequest(BaseModel):
    ids: List[str] = Field(min_length=1)


class CopyRequest(BaseModel):
    """Copy questions into other channels: a question belongs to one channel, so each gets its own copy."""
    ids: List[str] = Field(min_length=1, max_length=500)
    channels: List[str] = Field(min_length=1, max_length=20)


class QuestionLookupRequest(BaseModel):
    ids: List[str] = Field(min_length=1, max_length=500)
    format: Literal["native", "legacy"] = "native"


class QuestionListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[dict]


class GenerateRequest(BaseModel):
    document_id: str
    channel: str = "All"
    count: int = Field(5, ge=1, le=30)
    types: List[GeneratableType] = ["MCQ"]
    difficulty: Literal["Easy", "Medium", "Hard", "Mixed"] = "Medium"
    topics: List[str] = []
    instructions: str = Field("", max_length=1000)
    # auto: LLM first, topped up by templates; llm: LLM only (503 if down); template: offline only
    engine: Literal["auto", "llm", "template"] = "auto"
    policy_id: Optional[int] = None
    policy_title: Optional[str] = None


class GenerateResponse(BaseModel):
    document_id: str
    engine_used: str
    added: int
    skipped_duplicates: int
    warnings: List[str]
    questions: List[Question]


class TopicsResponse(BaseModel):
    document_id: str
    title: str
    concepts: List[dict]
    sections: List[dict]


class LegacyImportRequest(BaseModel):
    db_path: Optional[str] = None
    skip_placeholders: bool = True
    dry_run: bool = False


class LegacyImportResponse(BaseModel):
    source: str
    scanned: int
    imported: int
    already_present: int
    skipped_placeholders: int
    invalid: int
    dry_run: bool


class HealthResponse(BaseModel):
    service: str
    status: str
    pdf_service_reachable: bool
    llm_enabled: bool
    llm_mode: str
    question_count: int
