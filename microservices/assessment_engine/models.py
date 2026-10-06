"""The tables this service owns. assessments and attempts mirror the monolith's columns
exactly (same training.db tables); proctor_events is new and only this service writes it."""
from datetime import datetime
from typing import Iterator, Optional

from sqlalchemy import DateTime, Float, Integer, String, Text, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    policy_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(160))
    test_type: Mapped[str] = mapped_column(String(40), default="test")
    test_number: Mapped[int] = mapped_column(Integer, default=1)
    phase: Mapped[int] = mapped_column(Integer, default=2)
    channel: Mapped[str] = mapped_column(String(80), default="HSBC")
    max_marks: Mapped[int] = mapped_column(Integer, default=50)
    pass_percent: Mapped[float] = mapped_column(Float, default=70.0)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60)
    questions_json: Mapped[str] = mapped_column(Text)
    order: Mapped[int] = mapped_column(Integer, default=1)
    is_locked: Mapped[int] = mapped_column(Integer, default=1)
    active_window_start: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    active_window_end: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Approved")
    assigned_to_users: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Attempt(Base):
    """Shared with roleplay calls (attempt_type 'lead_roleplay'); this service writes only 'assessment' rows."""
    __tablename__ = "attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer)
    assessment_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    attempt_type: Mapped[str] = mapped_column(String(40), default="assessment")
    score_percent: Mapped[float] = mapped_column(Float, default=0)
    product_knowledge_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    persuasion_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    empathy_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    max_marks: Mapped[int] = mapped_column(Integer, default=100)
    earned_marks: Mapped[float] = mapped_column(Float, default=0)
    answers_json: Mapped[str] = mapped_column(Text, default="{}")
    ai_feedback: Mapped[str] = mapped_column(Text, default="")
    proctor_warnings: Mapped[int] = mapped_column(Integer, default=0)
    duration_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ProctorEvent(Base):
    """Server-side proctoring log (SEC-07): papers issued, violations reported, submissions."""
    __tablename__ = "proctor_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    assessment_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(60))  # paper_issued, violation, tab_switch, fullscreen_exit, submitted
    details: Mapped[str] = mapped_column(Text, default="{}")
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


_engine = None
_sessions = None


def init_db() -> None:
    """Connect (again) to settings.database_url and create the tables this service introduces."""
    global _engine, _sessions
    connect_args = {"check_same_thread": False, "timeout": 30} if settings.database_url.startswith("sqlite") else {}
    _engine = create_engine(settings.database_url, connect_args=connect_args)
    if settings.database_url.startswith("sqlite"):
        event.listen(_engine, "connect", lambda conn, _: conn.execute("PRAGMA busy_timeout = 30000"))
    _sessions = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    # Normally the monolith has made assessments/attempts already; on a fresh install the engine may start first
    Base.metadata.create_all(_engine, checkfirst=True)


def get_db() -> Iterator[Session]:
    db = _sessions()
    try:
        yield db
    finally:
        db.close()
