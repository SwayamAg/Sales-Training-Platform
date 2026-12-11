"""This service's own database: leads, and call attempts ('lead_roleplay', plus the legacy
'lead_practice' rows). Columns match the monolith's tables they were copied from."""
from datetime import datetime
from typing import Iterator, Optional

from pathlib import Path

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from ..common.legacy import import_once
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
    # Wealth signals in rupees, used with annual_income to set the segment (see leads.assessed_income)
    gst_value: Mapped[int] = mapped_column(Integer, default=0)       # yearly GST turnover of the lead's business
    vehicle_value: Mapped[int] = mapped_column(Integer, default=0)   # value of the vehicles the lead owns
    liabilities: Mapped[int] = mapped_column(Integer, default=0)     # outstanding loans and other liabilities
    # The learner (core-auth user) the lead is assigned to; None while it is in the pool. Was assigned_to_id.
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    # The product this lead is practised on: its brochure grades the learner's product claims
    policy_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ai_guidance: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Why performance matching gave this lead to its learner (e.g. "Matched to your strong persuasion")
    assignment_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class PolicyDocument(Base):
    """Which pdf-service document holds a policy's brochure (found by title, or indexed by this service)."""
    __tablename__ = "policy_documents"

    policy_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(180), default="")


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = {"sqlite_autoincrement": True}  # ids keep rising from settings.attempt_id_base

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


class AssignmentRule(Base):
    """Which learners get which unassigned leads. Lists are JSON arrays; an empty one matches anything."""
    __tablename__ = "assignment_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    position: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    categories: Mapped[str] = mapped_column(Text, default="[]")
    channel: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    team_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    user_ids: Mapped[str] = mapped_column(Text, default="[]")
    max_per_learner: Mapped[int] = mapped_column(Integer, default=0)  # 0: no limit
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


LEAD_PROFILE_FIELDS = [c.name for c in Lead.__table__.columns
                       if c.name not in ("id", "user_id", "ai_guidance", "assignment_reason")]

_sessions = None


def init_db() -> None:
    """Connect to this service's own database, create its tables, bring over legacy rows once,
    and give a brand-new install its demo leads."""
    global _sessions
    sqlite = settings.database_url.startswith("sqlite")
    if sqlite:
        Path(settings.database_url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(settings.database_url, connect_args={"check_same_thread": False, "timeout": 30} if sqlite else {})
    if sqlite:
        event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA busy_timeout = 30000"))
    _sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine, checkfirst=True)
    with engine.begin() as conn:  # databases made before leads had a product
        columns = {row[1] for row in conn.execute(text("PRAGMA table_info(leads)"))} if sqlite else {"policy_id"}
        if "policy_id" not in columns:
            conn.execute(text("ALTER TABLE leads ADD COLUMN policy_id INTEGER"))
        if sqlite and "assignment_reason" not in columns:
            conn.execute(text("ALTER TABLE leads ADD COLUMN assignment_reason TEXT"))
        if sqlite:
            if "assigned_to_id" in columns and "user_id" not in columns:  # naming standard: <entity>_id
                conn.execute(text("ALTER TABLE leads RENAME COLUMN assigned_to_id TO user_id"))
            for name in ("gst_value", "vehicle_value", "liabilities"):
                if name not in columns:
                    conn.execute(text(f"ALTER TABLE leads ADD COLUMN {name} INTEGER DEFAULT 0"))
    import_once(engine, settings.legacy_db_path, "legacy_import_v1", [
        (Lead.__table__, None, {"assigned_to_id": "user_id"}),
        (Attempt.__table__, "attempt_type IN ('lead_roleplay', 'lead_practice')"),
    ])
    if sqlite:
        with engine.begin() as conn:  # new call ids start at the base, legacy ids stay as they were
            conn.execute(text("INSERT INTO sqlite_sequence (name, seq) SELECT 'attempts', :b WHERE NOT EXISTS "
                              "(SELECT 1 FROM sqlite_sequence WHERE name = 'attempts')"), {"b": settings.attempt_id_base})
            conn.execute(text("UPDATE sqlite_sequence SET seq = :b WHERE name = 'attempts' AND seq < :b"),
                         {"b": settings.attempt_id_base})
    db = _sessions()
    try:
        from .leads import categorize_lead, demo_leads
        if not db.query(Lead).first():
            db.add_all(demo_leads())
        # segments come from income, GST turnover, vehicles and liabilities: correct leads stored under older rules
        for lead in db.query(Lead).all():
            category = categorize_lead({f: getattr(lead, f) for f in
                                        ("annual_income", "gst_value", "vehicle_value", "liabilities", "location", "family_profile")})
            if lead.category != category:
                lead.category = category
        db.commit()
    finally:
        db.close()


def session() -> Session:
    """A session outside a request (background lead matching)."""
    return _sessions()


def get_db() -> Iterator[Session]:
    db = _sessions()
    try:
        yield db
    finally:
        db.close()
