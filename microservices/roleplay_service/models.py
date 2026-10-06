"""The tables this service owns: leads, and attempts of type 'lead_roleplay' (same training.db
tables and columns as the monolith; assessment-engine writes the 'assessment' attempts)."""
from datetime import datetime
from typing import Iterator, Optional

from sqlalchemy import DateTime, Float, Integer, String, Text, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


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
    assigned_to_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ai_guidance: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class Attempt(Base):
    __tablename__ = "attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer)
    assessment_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # the lead id, for roleplay rows
    attempt_type: Mapped[str] = mapped_column(String(40), default="lead_roleplay")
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


LEAD_PROFILE_FIELDS = [c.name for c in Lead.__table__.columns if c.name not in ("id", "assigned_to_id", "ai_guidance")]

_sessions = None


def init_db() -> None:
    global _sessions
    connect_args = {"check_same_thread": False, "timeout": 30} if settings.database_url.startswith("sqlite") else {}
    engine = create_engine(settings.database_url, connect_args=connect_args)
    if settings.database_url.startswith("sqlite"):
        event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA busy_timeout = 30000"))
    _sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine, checkfirst=True)  # normally the monolith made them already


def get_db() -> Iterator[Session]:
    db = _sessions()
    try:
        yield db
    finally:
        db.close()
