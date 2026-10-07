from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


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


class UserProgress(Base):
    __tablename__ = "user_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)  # a core-auth-service user
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("learning_assets.id"), nullable=True)
    progress_type: Mapped[str] = mapped_column(String(40), default="video_watched")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# Tests, attempts and proctoring live in microservices/assessment_engine; leads and practice calls in
# microservices/roleplay_service. Each has its own database and copied its rows out of training.db once;
# the old tables there are no longer read or written.
# Users, teams and channels live in microservices/core_auth_service (own database).
