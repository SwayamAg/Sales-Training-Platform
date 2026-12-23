"""Request bodies: the monolith's shapes, so the gateway can pass the frontend's calls straight through."""
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ComposeRequest(BaseModel):
    """Request body for creating a test (the gateway fills in the questions)."""
    policy_id: Optional[int] = None
    title: str = Field(min_length=1)
    channel: Optional[str] = None
    team_id: Optional[int] = None
    duration_minutes: int = 60
    active_window_start: Optional[datetime] = None
    active_window_end: Optional[datetime] = None
    qids: List[str]
    # The question snapshots, resolved by the gateway from mcq-gen-service in qid order
    questions: List[Dict[str, Any]] = []
    assigned_users: Optional[List[int]] = None
    assign_mode: Optional[str] = None
    target_users: Optional[List[int]] = None
    pass_percent: float = 70.0
    max_marks: Optional[int] = None
    is_locked: int = 0
    is_dynamic: bool = False
    mcq_count: int = 0
    scenario_count: int = 0


class WindowUpdate(BaseModel):
    """Explicit nulls clear the window; omitted fields stay unchanged."""
    active_window_start: Optional[datetime] = None
    active_window_end: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    channel: Optional[str] = None
    status: Optional[str] = None
    title: Optional[str] = None
    pass_percent: Optional[float] = None
    is_locked: Optional[int] = None


class AssignRequest(BaseModel):
    """Who to assign a test to; replace drops the earlier assignees."""
    channel: Optional[str] = None
    team_id: Optional[int] = None
    user_ids: List[int] = []
    replace: bool = True


class BulkApprove(BaseModel):
    """Ids of tests to approve (empty means all)."""
    ids: List[int] = []


class SubmitRequest(BaseModel):
    """A learner's answers to a test."""
    user_id: Optional[int] = None  # only honoured for admins; learners always submit as themselves
    assessment_id: int
    answers: Dict[str, str]
    proctor_warnings: int = 0
    duration_seconds: Optional[int] = None


class ProctorEventIn(BaseModel):
    """A proctoring event reported by the browser."""
    event_type: str = Field("violation", max_length=60)
    assessment_id: Optional[int] = None
    details: Dict[str, Any] = {}


class QuestionReviewItem(BaseModel):
    """One question in a test and the review status to give it."""
    assessment_id: int
    question_index: int
    review_status: str = "Approved"


class QuestionReview(BaseModel):
    """Request body for reviewing several test questions."""
    items: List[QuestionReviewItem]
