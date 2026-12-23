"""This service's own database: tests, test attempts and the proctoring log. assessments and
attempts keep the monolith's columns (their rows were copied from training.db once)."""
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

from sqlalchemy import DateTime, Float, Integer, String, Text, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from ..common.legacy import import_once
from .config import settings


class Base(DeclarativeBase):
    """Base class for assessment-engine's models."""
    pass


class Assessment(Base):
    """A test. questions_json is a copy of its questions taken when it was built, so editing the question
    bank (mcq-gen-service) does not change a test already given."""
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
    # Position in the product's test sequence: passing one unlocks the next (was "order", an SQL keyword)
    path_position: Mapped[int] = mapped_column(Integer, default=1)
    is_locked: Mapped[int] = mapped_column(Integer, default=1)
    active_window_start: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    active_window_end: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Approved")
    user_ids: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list of learner ids (was assigned_to_users)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Attempt(Base):
    """Test attempts only (attempt_type 'assessment'); practice calls live in roleplay-service."""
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
    """Connect to this service's own database, create its tables and bring over legacy rows once."""
    global _engine, _sessions
    sqlite = settings.database_url.startswith("sqlite")
    if sqlite:
        Path(settings.database_url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
    _engine = create_engine(settings.database_url, connect_args={"check_same_thread": False, "timeout": 30} if sqlite else {})
    if sqlite:
        event.listen(_engine, "connect", lambda conn, _: conn.execute("PRAGMA busy_timeout = 30000"))
    _sessions = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(_engine, checkfirst=True)
    if sqlite:  # naming standard: a list of learner ids is user_ids
        with _engine.begin() as conn:
            columns = {row[1] for row in conn.execute(text("PRAGMA table_info(assessments)"))}
            if "assigned_to_users" in columns and "user_ids" not in columns:
                conn.execute(text("ALTER TABLE assessments RENAME COLUMN assigned_to_users TO user_ids"))
            if "order" in columns and "path_position" not in columns:
                conn.execute(text('ALTER TABLE assessments RENAME COLUMN "order" TO path_position'))
    import_once(_engine, settings.legacy_db_path, "legacy_import_v1", [
        (Assessment.__table__, None, {"assigned_to_users": "user_ids", "order": "path_position"}),
        (Attempt.__table__, "attempt_type = 'assessment'"),
        (ProctorEvent.__table__, None),
    ])


def get_db() -> Iterator[Session]:
    """FastAPI dependency: a database session, closed after the request."""
    db = _sessions()
    try:
        yield db
    finally:
        db.close()
