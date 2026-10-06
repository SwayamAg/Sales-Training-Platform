from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr


class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str = "training123"
    role: str = "sales"
    branch: str = "Unassigned"
    channel: str = "HSBC"
    enrollment_id: str = ""


class UserOut(BaseModel):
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
    name: str
    channel: str = "HSBC"
    description: str = ""
class TeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    channel: str
    description: str = ""



class ProductCreate(BaseModel):
    policy_id: int
    product_type: str
    title: str
    category: str = "Product Training"
    channel: str = "HSBC"
    voice: str = "default"
    additional_prompt: Optional[str] = None


class LoginRequest(BaseModel):
    email: EmailStr
    enrollment_id: str = ""
    password: str = ""


class StudyNotesRequest(BaseModel):
    asset_id: int
    policy_title: str = ""
    topic_title: str = ""


class ProgressUpdate(BaseModel):
    user_id: int
    asset_id: int
    progress_type: str = "video_watched"


class ChatRequest(BaseModel):
    user_id: Optional[int] = None
    message: str
    context: Optional[str] = None


class GenerateRequest(BaseModel):
    policy_id: int
    mcq_count: int = 15
    short_count: int = 6
    scenario_count: int = 6
    additional_prompt: Optional[str] = None


class AssessmentSubmit(BaseModel):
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
    user_id: int
    answers: dict[str, str]


class RoleplayMessage(BaseModel):
    role: str
    content: str


class RoleplayChatRequest(BaseModel):
    message_history: list[RoleplayMessage]


class RoleplayEvaluateRequest(BaseModel):
    user_id: int
    message_history: list[RoleplayMessage]


class TTSRequest(BaseModel):
    text: str
    voice: str = "en-IN-NeerjaNeural"


class QuestionReviewItem(BaseModel):
    assessment_id: int
    question_index: int
    review_status: str = "Approved"


class QuestionReviewRequest(BaseModel):
    items: list[QuestionReviewItem]


class BulkApproveRequest(BaseModel):
    ids: list[int] = []


class BulkDeleteQuestionsRequest(BaseModel):
    qids: list[str]


class TestComposeRequest(BaseModel):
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
    qid: str
    review_status: str = "Approved"


class QuestionBankReviewRequest(BaseModel):
    items: list[QuestionBankReviewItem]

class LeadAssignRequest(BaseModel):
    lead_ids: list[int] = []
    lead_id: Optional[int] = None  # single-lead form used by the Leads page
    channel: Optional[str] = None
    team_id: Optional[int] = None
    user_id: Optional[int] = None
    user_ids: list[int] = []  # "Assign Individually" / multi-select staff


class AssetAssignRequest(BaseModel):
    asset_id: Optional[int] = None
    channel: Optional[str] = None
    team_id: Optional[int] = None
    user_id: Optional[int] = None
    user_ids: list[int] = []

class QuestionGenerateRequest(BaseModel):
    policy_id: int
    prompt: str
    question_type: str

class QuestionAddRequest(BaseModel):
    policy_id: int
    channel: str
    question: dict
