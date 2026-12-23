"""SQLAlchemy models for the monolith's database (training.db)."""
from datetime import datetime
from typing import Optional
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


class Policy(Base):
    """A product (the UI says "Product"; the code and API say policy). One brochure, its videos and tests.
    FUTURE: the id is a plain INTEGER PRIMARY KEY, so SQLite hands a deleted policy's id to the next one.
    Other services key rows by policy_id and are not told about every delete; AUTOINCREMENT (or UUIDs)
    would stop a new product inheriting an old one's leftovers."""
    __tablename__ = "policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(180), index=True)
    product_type: Mapped[str] = mapped_column(String(80), default="Term Insurance")
    category: Mapped[str] = mapped_column(String(80), default="Product Training")
    # Comma-separated sales channel names, e.g. "HSBC, Canara". FUTURE: a policy_channels join table.
    channel: Mapped[str] = mapped_column(String(80), default="HSBC")
    target_customer: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    suitability_rules: Mapped[str] = mapped_column(Text, default="[]")
    # The uploaded brochure: uploaded_files.id (was document_id, before that source_document_id). The API still
    # calls it document_id. Not the pdf-service document id (a hex string such as "172b02988f02"): the
    # gateway's policy_documents table maps a policy to that one.
    file_id: Mapped[int | None] = mapped_column(ForeignKey("uploaded_files.id"), nullable=True)
    approval_status: Mapped[str] = mapped_column(String(40), default="Needs Review")
    user_ids: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list of learner ids (was assigned_to_users)
    is_archived: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class UploadedFile(Base):
    """An uploaded brochure file and its extracted text (was the documents table). pdf-service has its own
    documents table (chunks, search index) with string ids; the two are different records of the same file.
    The API calls these "documents" (/api/documents)."""
    __tablename__ = "uploaded_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(240))
    path: Mapped[str] = mapped_column(String(500))
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="Uploaded")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class LearningAsset(Base):
    """Training content shown to learners. asset_type: video_package (a generated video; body is its JSON,
    with video_type "regular" or "remedial"), question_bank or trainer_script. chapter is the course
    module the video belongs to. status: Needs Review, Approved, ..."""
    __tablename__ = "learning_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    policy_id: Mapped[int | None] = mapped_column(ForeignKey("policies.id"), nullable=True)
    chapter: Mapped[str] = mapped_column(String(120), default="General")
    title: Mapped[str] = mapped_column(String(180))
    asset_type: Mapped[str] = mapped_column(String(60))
    body: Mapped[str] = mapped_column(Text)
    ai_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Needs Review")
    user_ids: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list of learner ids (was assigned_to_users)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    policy = relationship("Policy")


class UserProgress(Base):
    """One row per thing a learner finished. Today progress_type is always video_watched."""
    __tablename__ = "user_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)  # a core-auth-service user
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("learning_assets.id"), nullable=True)
    progress_type: Mapped[str] = mapped_column(String(40), default="video_watched")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# Tests, attempts and proctoring live in microservices/assessment_engine; leads and practice calls in
# microservices/roleplay_service. Users, teams and channels live in microservices/core_auth_service.


class RoleplayScenario(Base):
    """A scripted practice customer (persona) for the Roleplay path, e.g. Sunita. Unlike leads, which are
    customers imported into roleplay-service."""
    __tablename__ = "roleplay_scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(180))
    category: Mapped[str] = mapped_column(String(80), default="Term Life")
    difficulty: Mapped[str] = mapped_column(String(40), default="Beginner")
    customer_name: Mapped[str] = mapped_column(String(120))
    customer_age: Mapped[int] = mapped_column(Integer)
    customer_occupation: Mapped[str] = mapped_column(String(120))
    customer_location: Mapped[str] = mapped_column(String(80))
    # family_profile and monthly_budget were dropped: personas now carry GST, vehicle and liabilities instead
    annual_income: Mapped[int] = mapped_column(Integer)
    # The persona's wealth signals in rupees: yearly GST turnover, vehicle value, outstanding loans/liabilities
    gst_value: Mapped[int] = mapped_column(Integer, default=0)
    vehicle_value: Mapped[int] = mapped_column(Integer, default=0)
    liabilities: Mapped[int] = mapped_column(Integer, default=0)
    existing_coverage: Mapped[str] = mapped_column(String(240), default="None")
    financial_goals: Mapped[str] = mapped_column(String(240), default="Family financial security")
    concerns: Mapped[str] = mapped_column(String(240), default="Affordability & claim settlement")
    objections_json: Mapped[str] = mapped_column(Text, default="[]")
    learning_objectives_json: Mapped[str] = mapped_column(Text, default="[]")
    initial_message: Mapped[str] = mapped_column(Text, default="Hello? Yes, who is this?")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class RoleplaySession(Base):
    """One practice conversation with a scenario. Its turns are roleplay_messages; its score, roleplay_evaluations."""
    __tablename__ = "roleplay_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("roleplay_scenarios.id"), index=True)
    status: Mapped[str] = mapped_column(String(40), default="in_progress")
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    turn_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    scenario = relationship("RoleplayScenario")
    messages = relationship("RoleplayMessage", back_populates="session", order_by="RoleplayMessage.order_index")
    evaluation = relationship("RoleplayEvaluation", back_populates="session", uselist=False)


class RoleplayMessage(Base):
    """One line of a roleplay session, from the trainee or the customer."""
    __tablename__ = "roleplay_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("roleplay_sessions.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))  # "trainee" or "customer"
    content: Mapped[str] = mapped_column(Text)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    session = relationship("RoleplaySession", back_populates="messages")


class RoleplayAssignment(Base):
    """A Roleplay scenario an admin assigned to a learner, optionally with a due date. Every learner also has
    every scenario on their path automatically; an assignment adds the trainer's request and deadline."""
    __tablename__ = "roleplay_assignments"
    __table_args__ = (UniqueConstraint("scenario_id", "user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("roleplay_scenarios.id"), index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)  # a core-auth-service user
    trainer_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # the admin who assigned it (was assigned_by)
    due_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class RoleplayEvaluation(Base):
    """The scores and feedback for a finished roleplay session."""
    __tablename__ = "roleplay_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("roleplay_sessions.id"), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    overall_score: Mapped[float] = mapped_column(Float, default=0.0)
    empathy_score: Mapped[float] = mapped_column(Float, default=0.0)
    persuasion_score: Mapped[float] = mapped_column(Float, default=0.0)
    product_knowledge_score: Mapped[float] = mapped_column(Float, default=0.0)
    empathy_breakdown_json: Mapped[str] = mapped_column(Text, default="{}")
    persuasion_breakdown_json: Mapped[str] = mapped_column(Text, default="{}")
    product_breakdown_json: Mapped[str] = mapped_column(Text, default="{}")
    strengths_json: Mapped[str] = mapped_column(Text, default="[]")
    improvements_json: Mapped[str] = mapped_column(Text, default="[]")
    missed_opportunities_json: Mapped[str] = mapped_column(Text, default="[]")
    verified_claims_json: Mapped[str] = mapped_column(Text, default="[]")
    incorrect_claims_json: Mapped[str] = mapped_column(Text, default="[]")
    unverified_claims_json: Mapped[str] = mapped_column(Text, default="[]")
    critical_misinformation_flag: Mapped[int] = mapped_column(Integer, default=0)
    suggested_responses_json: Mapped[str] = mapped_column(Text, default="[]")
    coach_feedback: Mapped[str] = mapped_column(Text, default="")
    scorecard_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # roleplay-service's grounded scorecard
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    session = relationship("RoleplaySession", back_populates="evaluation")
