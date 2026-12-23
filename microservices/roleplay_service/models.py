"""This service's own database: leads, and practice calls on them (lead_calls: 'lead_roleplay', plus the legacy
'lead_practice' rows). Columns match the monolith's tables they were copied from."""
from datetime import datetime
from typing import Iterator, Optional

from pathlib import Path

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from ..common.legacy import import_once
from .config import settings


class Base(DeclarativeBase):
    """Base class for roleplay-service's models."""
    pass


class Lead(Base):
    """A sales lead: a (sample) customer a learner practises calling."""
    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    masked_phone: Mapped[str] = mapped_column(String(40))
    age: Mapped[int] = mapped_column(Integer)
    cibil_score: Mapped[int] = mapped_column(Integer)
    annual_income: Mapped[int] = mapped_column(Integer)
    location: Mapped[str] = mapped_column(String(80))
    # Area and car type, e.g. "Rural · Hatchback" (was segment)
    profile_tag: Mapped[str] = mapped_column(String(80), index=True)
    # Wealth segment from the assessed income, e.g. "Rural HNI", "Affluent" (see leads.wealth_segment_of; was category)
    wealth_segment: Mapped[str] = mapped_column(String(80), default="Unknown")
    occupation: Mapped[str] = mapped_column(String(160))  # e.g. "Business Owner", "Salaried Professional" (was family_profile)
    intent: Mapped[str] = mapped_column(String(120))
    vehicle_profile: Mapped[str] = mapped_column(String(160), default="Unknown")
    asset_signal: Mapped[str] = mapped_column(String(160), default="Unknown")
    lead_source: Mapped[str] = mapped_column(String(160), default="Unknown")
    digital_signal: Mapped[str] = mapped_column(String(160), default="Unknown")
    confidence_level: Mapped[str] = mapped_column(String(60), default="Medium")
    inferred_need: Mapped[str] = mapped_column(String(180), default="Protection discussion")
    # Indian data sources, typed in or imported from CSV. cibil_score: credit score (300-900);
    # epfo_status: provident-fund (salaried) record; gst_registration: whether the business is GST
    # registered; vahan_no: vehicle registration number (VAHAN is the national vehicle register).
    # FUTURE: fetch these from verified APIs (GSTN taxpayer search, VAHAN, a credit bureau, EPFO through
    # an account aggregator) with the customer's consent, instead of trusting the CSV.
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


class LeadCall(Base):
    """A scored practice call on a lead (was the attempts table). The API still returns these rows with the
    test-attempt field names (assessment_id = lead_id) because the frontend lists calls and tests together.
    Ids start at settings.attempt_id_base so they never clash with test attempt ids."""
    __tablename__ = "lead_calls"
    __table_args__ = {"sqlite_autoincrement": True}  # ids keep rising from settings.attempt_id_base

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer)
    lead_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # was assessment_id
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
    wealth_segments: Mapped[str] = mapped_column(Text, default="[]")  # was categories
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
    if sqlite:
        _rename_old_names(engine)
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
        (Lead.__table__, None, {"assigned_to_id": "user_id", "segment": "profile_tag", "category": "wealth_segment",
                                "family_profile": "occupation"}),
        (LeadCall.__table__, "attempt_type IN ('lead_roleplay', 'lead_practice')", {"assessment_id": "lead_id"}, "attempts"),
    ])
    if sqlite:
        with engine.begin() as conn:  # new call ids start at the base, legacy ids stay as they were
            conn.execute(text("INSERT INTO sqlite_sequence (name, seq) SELECT 'lead_calls', :b WHERE NOT EXISTS "
                              "(SELECT 1 FROM sqlite_sequence WHERE name = 'lead_calls')"), {"b": settings.attempt_id_base})
            conn.execute(text("UPDATE sqlite_sequence SET seq = :b WHERE name = 'lead_calls' AND seq < :b"),
                         {"b": settings.attempt_id_base})
    db = _sessions()
    try:
        from .leads import demo_leads, wealth_segment_of
        if not db.query(Lead).first():
            db.add_all(demo_leads())
        # segments come from income, GST turnover, vehicles and liabilities: correct leads stored under older rules
        for lead in db.query(Lead).all():
            segment = wealth_segment_of({f: getattr(lead, f) for f in
                                         ("annual_income", "gst_value", "vehicle_value", "liabilities", "location", "occupation")})
            if lead.wealth_segment != segment:
                lead.wealth_segment = segment
        db.commit()
    finally:
        db.close()


# Old name -> new name, applied in place at start-up (SQLite keeps the data and the row ids)
RENAMED_TABLES = {"attempts": "lead_calls"}
RENAMED_COLUMNS = {
    "leads": {"segment": "profile_tag", "category": "wealth_segment", "family_profile": "occupation"},
    "lead_calls": {"assessment_id": "lead_id"},
    "assignment_rules": {"categories": "wealth_segments"},
}


def _rename_old_names(engine) -> None:
    """Bring a database made before the naming clean-up to the current names."""
    with engine.begin() as conn:
        tables = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'"))}
        for old, new in RENAMED_TABLES.items():
            if old in tables and new not in tables:
                conn.execute(text(f'ALTER TABLE "{old}" RENAME TO "{new}"'))
                if "sqlite_sequence" in tables:
                    conn.execute(text("UPDATE sqlite_sequence SET name = :new WHERE name = :old"), {"new": new, "old": old})
                tables = (tables - {old}) | {new}
        for table, renames in RENAMED_COLUMNS.items():
            if table not in tables:
                continue
            columns = {r[1] for r in conn.execute(text(f'PRAGMA table_info("{table}")'))}
            for old, new in renames.items():
                if old in columns and new not in columns:
                    conn.execute(text(f'ALTER TABLE "{table}" RENAME COLUMN "{old}" TO "{new}"'))
        conn.execute(text("DROP INDEX IF EXISTS ix_leads_segment"))
        if "leads" in tables:
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_leads_profile_tag ON leads (profile_tag)"))


def session() -> Session:
    """A session outside a request (background lead matching)."""
    return _sessions()


def get_db() -> Iterator[Session]:
    """FastAPI dependency: a database session, closed after the request."""
    db = _sessions()
    try:
        yield db
    finally:
        db.close()
