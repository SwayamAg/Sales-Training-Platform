"""core-auth-service's own database: users, teams, team membership and sales channels.
Columns match the monolith's tables they were copied from, plus token_version."""
from datetime import datetime
from pathlib import Path
from typing import Iterator

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Table, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from ..common.legacy import import_once
from .config import settings


class Base(DeclarativeBase):
    """Base class for core-auth-service's models."""
    pass


team_members = Table(
    "team_members", Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id"), primary_key=True),
    Column("team_id", Integer, ForeignKey("teams.id"), primary_key=True),
)


class User(Base):
    """A user who can sign in: an admin (trainer) or a sales learner."""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    enrollment_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    password_hash: Mapped[str] = mapped_column(String(255), default="")
    role: Mapped[str] = mapped_column(String(40), default="sales")
    branch: Mapped[str] = mapped_column(String(80), default="Unassigned")
    channel: Mapped[str] = mapped_column(String(80), default="HSBC")
    active: Mapped[int] = mapped_column(Integer, default=1)
    # Running skill averages (0-100) kept here so lists and dashboards need not ask assessment-engine and
    # roleplay-service. FUTURE: compute them in analytics-service and drop the copies.
    product_knowledge_score: Mapped[float] = mapped_column(Float, default=0.0)
    persuasion_score: Mapped[float] = mapped_column(Float, default=0.0)
    empathy_score: Mapped[float] = mapped_column(Float, default=0.0)
    cheat_count: Mapped[int] = mapped_column(Integer, default=0)  # proctoring violations across all tests
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # Bumped when the password, role or active flag changes: tokens issued before stop working
    token_version: Mapped[int] = mapped_column(Integer, default=0)

    teams = relationship("Team", secondary=team_members, back_populates="members")


class Team(Base):
    """A sales campaign (the UI says "Sales campaign"; the code and API say team). Members: team_members."""
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    channel: Mapped[str] = mapped_column(String(255), default="HSBC")  # comma-separated channel names
    description: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    members = relationship("User", secondary=team_members, back_populates="teams")


class SalesChannel(Base):
    """A distribution channel (HSBC, Canara, ...). Other tables refer to a channel by its name, not its id."""
    __tablename__ = "sales_channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


DEFAULT_CHANNELS = ["HSBC", "Canara", "Direct Distribution", "Agency"]
_sessions = None


def init_db() -> None:
    """Own database, one-time import from training.db, then first users and channels for a new install."""
    global _sessions
    sqlite = settings.database_url.startswith("sqlite")
    if sqlite:
        Path(settings.database_url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(settings.database_url, connect_args={"check_same_thread": False, "timeout": 30} if sqlite else {})
    if sqlite:
        event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA busy_timeout = 30000"))
    _sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine, checkfirst=True)
    import_once(engine, settings.legacy_db_path, "legacy_import_v1", [
        (User.__table__, None), (Team.__table__, None), (team_members, None), (SalesChannel.__table__, None)])
    from .seed import seed_if_empty
    db = _sessions()
    try:
        seed_if_empty(db)
    finally:
        db.close()


def get_db() -> Iterator[Session]:
    """FastAPI dependency: a database session, closed after the request."""
    db = _sessions()
    try:
        yield db
    finally:
        db.close()
