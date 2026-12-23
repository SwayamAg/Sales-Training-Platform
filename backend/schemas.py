"""Request and response models for the monolith's API."""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr


class UserCreate(BaseModel):
    """Request body for creating a user."""
    name: str
    email: EmailStr
    password: str = "training123"
    role: str = "sales"
    branch: str = "Unassigned"
    channel: str = "HSBC"
    enrollment_id: str = ""


class UserOut(BaseModel):
    """A user as returned by the API (no password hash)."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    role: str
    branch: str
    channel: str
    active: int
    enrollment_id: str = ""
    team_ids: list[int] = []
    product_knowledge_score: float = 0.0
    persuasion_score: float = 0.0
    empathy_score: float = 0.0


class TeamCreate(BaseModel):
    """Request body for creating a team."""
    name: str
    channel: str = "HSBC"
    description: str = ""
class TeamOut(BaseModel):
    """A team as returned by the API."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    channel: str
    description: str = ""



class ProductCreate(BaseModel):
    """Request body for creating a training product from a policy."""
    policy_id: int
    product_type: str
    title: str
    category: str = "Product Training"
    channel: str = "HSBC"
    voice: str = "default"
    additional_prompt: Optional[str] = None


class LoginRequest(BaseModel):
    """Request body for signing in."""
    email: EmailStr
    enrollment_id: str = ""
    password: str = ""


class StudyNotesRequest(BaseModel):
    """Request body for study notes on a learning asset."""
    asset_id: int
    policy_title: str = ""
    topic_title: str = ""


class ProgressUpdate(BaseModel):
    """Request body for recording a learner's progress on an asset."""
    user_id: int
    asset_id: int
    progress_type: str = "video_watched"


class ChatRequest(BaseModel):
    """Request body for a question to the training coach chat."""
    user_id: Optional[int] = None
    message: str
    context: Optional[str] = None


class GenerateRequest(BaseModel):
    """Request body for generating learning assets for a policy."""
    policy_id: int
    mcq_count: int = 15
    short_count: int = 6
    scenario_count: int = 6
    additional_prompt: Optional[str] = None


class AssessmentSubmit(BaseModel):
    """A learner's answers to a test."""
    user_id: int
    assessment_id: int
    answers: dict[str, str]
    proctor_warnings: int = 0
    duration_seconds: Optional[int] = None


class AssessmentWindowUpdate(BaseModel):
    """Update assessment active window and configuration."""
    active_window_start: Optional[datetime] = None
    active_window_end: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    channel: Optional[str] = None
    status: Optional[str] = None
    title: Optional[str] = None
    pass_percent: Optional[float] = None
    is_locked: Optional[int] = None


class AssessmentAssignRequest(BaseModel):
    """Who a test is for. `channel` alone means everyone in that channel;
    `team_id` / `user_ids` add specific learners (the test channel becomes 'Global')."""
    channel: Optional[str] = None
    team_id: Optional[int] = None
    user_ids: list[int] = []
    replace: bool = True


class LeadPracticeSubmit(BaseModel):
    """A learner's answers to a lead practice exercise."""
    user_id: int
    answers: dict[str, str]


class RoleplayMessage(BaseModel):
    """One line of a roleplay conversation."""
    role: str
    content: str


class RoleplayChatRequest(BaseModel):
    """The conversation so far, for the next customer reply."""
    message_history: list[RoleplayMessage]


class RoleplayEvaluateRequest(BaseModel):
    """A finished roleplay conversation to score."""
    user_id: int
    message_history: list[RoleplayMessage]


class TTSRequest(BaseModel):
    """Text to turn into speech, and the voice to use."""
    text: str
    voice: str = "en-IN-NeerjaNeural"


class QuestionReviewItem(BaseModel):
    """One test question and the review status to give it."""
    assessment_id: int
    question_index: int
    review_status: str = "Approved"


class QuestionReviewRequest(BaseModel):
    """Request body for reviewing several test questions."""
    items: list[QuestionReviewItem]


class BulkApproveRequest(BaseModel):
    """Ids of assets to approve (empty means all)."""
    ids: list[int] = []


class BulkDeleteQuestionsRequest(BaseModel):
    """Ids of questions to delete."""
    qids: list[str]


class TestComposeRequest(BaseModel):
    """Request body for building a test from question-bank questions."""
    policy_id: Optional[int] = None
    title: str
    channel: Optional[str] = None
    team_id: Optional[int] = None
    duration_minutes: int = 60
    active_window_start: Optional[datetime] = None
    active_window_end: Optional[datetime] = None
    qids: list[str]
    assigned_users: Optional[list[int]] = None
    # Sent by the Assign dialog: assign_mode "staff" + target_users
    assign_mode: Optional[str] = None
    target_users: Optional[list[int]] = None
    pass_percent: float = 70.0
    max_marks: Optional[int] = None
    is_locked: int = 0
    is_dynamic: bool = False
    mcq_count: int = 0
    scenario_count: int = 0
    # Filled in by the API gateway from mcq-gen-service; clients leave it out
    questions: Optional[list[dict]] = None


class QuestionBankReviewItem(BaseModel):
    """One question-bank question and the review status to give it."""
    qid: str
    review_status: str = "Approved"


class QuestionBankReviewRequest(BaseModel):
    """Request body for reviewing several question-bank questions."""
    items: list[QuestionBankReviewItem]

class LeadAssignRequest(BaseModel):
    """Request body for assigning leads by channel, team or users."""
    lead_ids: list[int] = []
    lead_id: Optional[int] = None  # single-lead form used by the Leads page
    channel: Optional[str] = None
    team_id: Optional[int] = None
    user_id: Optional[int] = None
    user_ids: list[int] = []  # "Assign Individually" / multi-select staff


class AssetAssignRequest(BaseModel):
    """Request body for assigning an asset or policy by channel, team or users."""
    asset_id: Optional[int] = None
    channel: Optional[str] = None
    team_id: Optional[int] = None
    user_id: Optional[int] = None
    user_ids: list[int] = []

class QuestionGenerateRequest(BaseModel):
    """Request body for having the AI write one question."""
    policy_id: int
    prompt: str
    question_type: str

class QuestionAddRequest(BaseModel):
    """Request body for adding one question to a policy's question bank."""
    policy_id: int
    channel: str
    question: dict
