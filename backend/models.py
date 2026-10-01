from datetime import datetime
from sqlalchemy import Table, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

team_members = Table(
    "team_members",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id"), primary_key=True),
    Column("team_id", Integer, ForeignKey("teams.id"), primary_key=True)
)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    enrollment_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    password_hash: Mapped[str] = mapped_column(String(180), default="")
    role: Mapped[str] = mapped_column(String(40), default="sales")
    branch: Mapped[str] = mapped_column(String(80), default="Unassigned")
    channel: Mapped[str] = mapped_column(String(80), default="HSBC")
    active: Mapped[int] = mapped_column(Integer, default=1)
    product_knowledge_score: Mapped[float] = mapped_column(Float, default=0.0)
    persuasion_score: Mapped[float] = mapped_column(Float, default=0.0)
    empathy_score: Mapped[float] = mapped_column(Float, default=0.0)
    cheat_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    teams = relationship("Team", secondary=team_members, back_populates="members")


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    channel: Mapped[str] = mapped_column(String(255), default="HSBC")
    description: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    members = relationship("User", secondary=team_members, back_populates="teams")


class SalesChannel(Base):
    __tablename__ = "sales_channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Policy(Base):
    __tablename__ = "policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(180), index=True)
    product_type: Mapped[str] = mapped_column(String(80), default="Term Insurance")
    category: Mapped[str] = mapped_column(String(80), default="Product Training")
    channel: Mapped[str] = mapped_column(String(80), default="HSBC")
    target_customer: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    suitability_rules: Mapped[str] = mapped_column(Text, default="[]")
    source_document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    approval_status: Mapped[str] = mapped_column(String(40), default="Needs Review")
    assigned_to_users: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_archived: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(240))
    path: Mapped[str] = mapped_column(String(500))
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="Uploaded")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class LearningAsset(Base):
    __tablename__ = "learning_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    policy_id: Mapped[int | None] = mapped_column(ForeignKey("policies.id"), nullable=True)
    chapter: Mapped[str] = mapped_column(String(120), default="General")
    title: Mapped[str] = mapped_column(String(180))
    asset_type: Mapped[str] = mapped_column(String(60))
    body: Mapped[str] = mapped_column(Text)
    ai_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Needs Review")
    assigned_to_users: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    policy = relationship("Policy")


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    policy_id: Mapped[int | None] = mapped_column(ForeignKey("policies.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(160))
    test_type: Mapped[str] = mapped_column(String(40), default="test")  # test, final_exam
    test_number: Mapped[int] = mapped_column(Integer, default=1)
    phase: Mapped[int] = mapped_column(Integer, default=2)
    channel: Mapped[str] = mapped_column(String(80), default="HSBC")  # HSBC, Canara, Direct Distribution, Agency
    max_marks: Mapped[int] = mapped_column(Integer, default=50)
    pass_percent: Mapped[float] = mapped_column(Float, default=70.0)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60)
    questions_json: Mapped[str] = mapped_column(Text)
    order: Mapped[int] = mapped_column(Integer, default=1)
    is_locked: Mapped[int] = mapped_column(Integer, default=1)  # 1 = locked, 0 = unlocked
    active_window_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    active_window_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Approved")
    assigned_to_users: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Attempt(Base):
    __tablename__ = "attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    assessment_id: Mapped[int | None] = mapped_column(ForeignKey("assessments.id"), nullable=True)
    attempt_type: Mapped[str] = mapped_column(String(40), default="assessment")
    score_percent: Mapped[float] = mapped_column(Float, default=0)
    product_knowledge_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    persuasion_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    empathy_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_marks: Mapped[int] = mapped_column(Integer, default=100)
    earned_marks: Mapped[float] = mapped_column(Float, default=0)
    answers_json: Mapped[str] = mapped_column(Text, default="{}")
    ai_feedback: Mapped[str] = mapped_column(Text, default="")
    proctor_warnings: Mapped[int] = mapped_column(Integer, default=0)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    masked_phone: Mapped[str] = mapped_column(String(40))
    age: Mapped[int] = mapped_column(Integer)
    cibil_score: Mapped[int] = mapped_column(Integer)
    annual_income: Mapped[int] = mapped_column(Integer)
    location: Mapped[str] = mapped_column(String(80))
    segment: Mapped[str] = mapped_column(String(80), index=True)
    category: Mapped[str] = mapped_column(String(80), default="Unknown")
    family_profile: Mapped[str] = mapped_column(String(160))

    intent: Mapped[str] = mapped_column(String(120))
    vehicle_profile: Mapped[str] = mapped_column(String(160), default="Unknown")
    asset_signal: Mapped[str] = mapped_column(String(160), default="Unknown")
    lead_source: Mapped[str] = mapped_column(String(160), default="Unknown")
    digital_signal: Mapped[str] = mapped_column(String(160), default="Unknown")
    confidence_level: Mapped[str] = mapped_column(String(60), default="Medium")
    inferred_need: Mapped[str] = mapped_column(String(180), default="Protection discussion")
    epfo_status: Mapped[str] = mapped_column(String(80), default="Unknown")
    gst_registration: Mapped[str] = mapped_column(String(80), default="No")
    vahan_no: Mapped[str] = mapped_column(String(40), default="")
    tier: Mapped[str] = mapped_column(String(20), default="Medium")
    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ai_guidance: Mapped[str | None] = mapped_column(Text, nullable=True)


class UserProgress(Base):
    __tablename__ = "user_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("learning_assets.id"), nullable=True)
    progress_type: Mapped[str] = mapped_column(String(40), default="video_watched")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class TestProgress(Base):
    __tablename__ = "test_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id"), index=True)
    test_number: Mapped[int] = mapped_column(Integer)  # 1, 2, or 3
    status: Mapped[str] = mapped_column(String(40), default="locked")  # locked, unlocked, attempted, passed
    best_score: Mapped[float] = mapped_column(Float, default=0)
    last_attempt_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
