"""core-auth-service: users, teams, sales channels, login and tokens.

Only POST /auth/login is open. Everything else needs the internal service token: the gateway
(adding the verified caller's X-User-* headers) or another service. Responses keep the
monolith's shapes, so the frontend is unchanged."""
from contextlib import asynccontextmanager
import hmac
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..common.identity import Caller, caller
from . import tokens
from .config import settings
from .models import SalesChannel, Team, User, get_db, init_db
from .passwords import hash_password, verify_password
from .ratelimit import LoginLimiter

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Run startup when the app starts."""
    startup()
    yield


app = FastAPI(title="Sales Training Platform - Core Auth Service", version="1.0.0", lifespan=lifespan)
limiter = LoginLimiter(settings.login_ip_attempts, settings.login_ip_window_seconds,
                       settings.login_email_failures, settings.login_email_window_seconds)
_DUMMY_HASH = None  # spends the same time on unknown emails as on known ones


def startup() -> None:
    """Create the database and prepare a dummy hash, so a login for an unknown email takes as long as a real one."""
    global _DUMMY_HASH
    init_db()
    _DUMMY_HASH = hash_password("dummy-password", settings.scrypt_n, settings.scrypt_r, settings.scrypt_p)


# ── Who may call ─────────────────────────────────────────────────────────────
def internal(x_internal_token: Optional[str] = Header(None)) -> None:
    """FastAPI dependency: the request must carry the service token (403 otherwise)."""
    if not x_internal_token or not hmac.compare_digest(x_internal_token, tokens.internal_token()):
        raise HTTPException(status_code=403, detail="Service route")


def via_gateway(_: None = Depends(internal), who: Caller = Depends(caller)) -> Caller:
    """FastAPI dependency: a request from the gateway, with the caller it verified."""
    return who


def gateway_admin(who: Caller = Depends(via_gateway)) -> Caller:
    """FastAPI dependency: a request from the gateway on behalf of an admin (403 otherwise)."""
    if not who.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return who


# ── Shapes (as the monolith returned them) ───────────────────────────────────
HIDDEN = {"password_hash", "token_version"}
USER_OUT = ("id", "name", "email", "role", "branch", "channel", "active", "enrollment_id", "team_ids",
            "product_knowledge_score", "persuasion_score", "empathy_score")
INTERNAL_FIELDS = ("id", "name", "email", "role", "channel", "branch", "enrollment_id", "active", "cheat_count",
                   "product_knowledge_score", "persuasion_score", "empathy_score")


def _iso(value):
    """Format datetimes as ISO strings ending in Z; other values pass through."""
    return value.isoformat() + "Z" if isinstance(value, datetime) else value


def user_row(user: User) -> Dict[str, Any]:
    """A user as a dict with every column except secrets, plus their team ids."""
    data = {c.name: _iso(getattr(user, c.name)) for c in User.__table__.columns if c.name not in HIDDEN}
    data["team_ids"] = [t.id for t in user.teams]
    return data


def user_out(user: User) -> Dict[str, Any]:
    """A user as the API returns it (the public fields only)."""
    row = user_row(user)
    return {k: row[k] for k in USER_OUT}


def team_out(team: Team) -> Dict[str, Any]:
    """A team as the API returns it."""
    return {"id": team.id, "name": team.name, "channel": team.channel, "description": team.description or ""}


def team_row(team: Team) -> Dict[str, Any]:
    """A team as a dict with every column."""
    return {c.name: _iso(getattr(team, c.name)) for c in Team.__table__.columns}


def _user(db: Session, user_id: int) -> User:
    """Return a user by id (404 if not found)."""
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _hash(password: str) -> str:
    """Hash a password with the configured scrypt cost."""
    return hash_password(password, settings.scrypt_n, settings.scrypt_r, settings.scrypt_p)


@app.get("/health")
def health():
    """Health check."""
    return {"service": settings.service_name, "status": "healthy"}


# ── Login (the only open route) ──────────────────────────────────────────────
class LoginRequest(BaseModel):
    """Request body for signing in."""
    email: EmailStr
    password: str = ""
    enrollment_id: str = ""


# FUTURE: email + password accounts managed here. Bank staff would normally sign in with the employer's
# single sign-on (OpenID Connect / SAML, e.g. Microsoft Entra ID), which also handles leavers.
@app.post("/auth/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Sign in with email and password and return a token and the user.

    Failed attempts are rate-limited per IP and per email, and unknown emails and wrong
    passwords get the same answer. Old monolith hashes are upgraded to scrypt on success.
    """
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0].strip()
    email = payload.email.lower().strip()
    wait = limiter.retry_after(ip, email)
    if wait:
        return JSONResponse(status_code=429, headers={"Retry-After": str(wait)},
                            content={"detail": f"Too many sign-in attempts. Try again in {max(1, round(wait / 60))} minute(s)."})
    user = db.query(User).filter(func.lower(User.email) == email, User.active == 1).first()
    ok, upgrade = verify_password(payload.password, user.password_hash if user else _DUMMY_HASH)
    if user and ok and payload.enrollment_id and user.enrollment_id \
            and payload.enrollment_id.strip().upper() != user.enrollment_id.strip().upper():
        ok = False
    if not (user and ok):  # one message for every failure: no hint which part was wrong
        limiter.failed(email)
        raise HTTPException(status_code=401, detail="Invalid credentials")
    limiter.succeeded(email)
    if upgrade:  # the monolith's unsalted hash: replace it now that we know the password
        user.password_hash = _hash(payload.password)
        db.commit()
    return {"token": tokens.issue(user), "user": user_row(user)}


# ── For the gateway and the services ─────────────────────────────────────────
class TokenIn(BaseModel):
    """A login token to verify."""
    token: str


@app.post("/auth/verify", dependencies=[Depends(internal)])
def verify(payload: TokenIn, db: Session = Depends(get_db)):
    """The gateway's check on every request: valid, unexpired, not revoked, account still active."""
    claims = tokens.decode(payload.token)
    user = db.get(User, int(claims["sub"])) if claims and claims["sub"].isdigit() else None
    if not user or not user.active or claims["ver"] != (user.token_version or 0):
        raise HTTPException(status_code=401, detail="Not authenticated")
    return {"id": user.id, "name": user.name, "role": user.role, "channel": user.channel, "active": user.active,
            "expires_at": claims["exp"], "seconds_left": int(claims["exp"] - time.time())}


@app.get("/internal/users", dependencies=[Depends(internal)])
def internal_users(db: Session = Depends(get_db)) -> List[dict]:
    """Every user's internal fields, for other services."""
    return [{f: getattr(u, f) for f in INTERNAL_FIELDS} for u in db.query(User).all()]


@app.get("/internal/users/{user_id}", dependencies=[Depends(internal)])
def internal_user(user_id: int, db: Session = Depends(get_db)) -> dict:
    """One user's internal fields, for other services."""
    user = _user(db, user_id)
    return {f: getattr(user, f) for f in INTERNAL_FIELDS}


class LearnerQuery(BaseModel):
    """Which learners to find: by channel, team and/or user ids."""
    channel: Optional[str] = None
    team_id: Optional[int] = None
    user_ids: List[int] = []


@app.post("/internal/users/resolve", dependencies=[Depends(internal)])
def resolve(payload: LearnerQuery, db: Session = Depends(get_db)) -> dict:
    """Active users addressed by explicit ids, a team, and/or every learner of a channel."""
    ids = list(payload.user_ids)
    if payload.team_id:
        team = db.get(Team, payload.team_id)
        if team:
            ids.extend(u.id for u in team.members)
    if payload.channel:
        ids.extend(u.id for u in db.query(User).filter(User.channel == payload.channel, User.role == "sales"))
    active = {u.id for u in db.query(User).filter(User.id.in_(ids), User.active == 1)} if ids else set()
    return {"user_ids": [uid for uid in dict.fromkeys(ids) if uid in active]}


class SkillScores(BaseModel):
    """A user's average skill scores; fields left out stay as they are."""
    product_knowledge_score: Optional[float] = None
    empathy_score: Optional[float] = None
    persuasion_score: Optional[float] = None


@app.put("/internal/users/{user_id}/skills", dependencies=[Depends(internal)])
def store_skills(user_id: int, payload: SkillScores, db: Session = Depends(get_db)) -> dict:
    """Averages computed by analytics-service from the learner's tests and calls."""
    user = _user(db, user_id)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(user, field, value)
    db.commit()
    return {"ok": True}


@app.post("/internal/users/{user_id}/violation", dependencies=[Depends(internal)])
def add_violation(user_id: int, db: Session = Depends(get_db)) -> dict:
    """Add one proctoring violation to a user and return their new total."""
    user = _user(db, user_id)
    user.cheat_count = (user.cheat_count or 0) + 1
    db.commit()
    return {"cheat_count": user.cheat_count}


@app.get("/export/bootstrap")
def export_bootstrap(who: Caller = Depends(via_gateway), db: Session = Depends(get_db)) -> dict:
    """The bootstrap's users, teams and channels. Learners see only themselves (BUG-09)."""
    if not db.query(SalesChannel).first():
        from .seed import seed_if_empty
        seed_if_empty(db)
    users = db.query(User).all() if who.is_admin else [u for u in [db.get(User, who.id)] if u]
    return {"users": [user_row(u) for u in users], "teams": [team_row(t) for t in db.query(Team).all()],
            "channels": [c.name for c in db.query(SalesChannel).all()]}


# ── User management (admin, through the gateway) ─────────────────────────────
class UserCreate(BaseModel):
    """Request body for creating a user."""
    name: str
    email: EmailStr
    password: str = "training123"
    role: str = "sales"
    branch: str = "Unassigned"
    channel: str = "HSBC"
    enrollment_id: str = ""


@app.get("/users")
def list_users(who: Caller = Depends(gateway_admin), db: Session = Depends(get_db)) -> List[dict]:
    """List all users, newest first (admins only)."""
    return [user_out(u) for u in db.query(User).order_by(User.id.desc()).all()]


@app.post("/users")
def create_user(payload: UserCreate, who: Caller = Depends(gateway_admin), db: Session = Depends(get_db)) -> dict:
    """Create a user (admins only). Emails must be unique, ignoring case."""
    if db.query(User).filter(func.lower(User.email) == payload.email.lower()).first():
        raise HTTPException(status_code=400, detail="Email already exists")
    data = payload.model_dump()
    user = User(**{k: v for k, v in data.items() if k != "password"}, password_hash=_hash(data["password"]))
    db.add(user)
    db.commit()
    return user_out(user)


@app.put("/users/{user_id}")
def update_user(user_id: int, payload: Dict[str, Any] = Body(...), who: Caller = Depends(gateway_admin),
                db: Session = Depends(get_db)) -> dict:
    """Update a user (admins only).

    Changing their role, channel, email or password signs them out everywhere.
    """
    user = _user(db, user_id)
    revoke = False
    for field in ("name", "branch", "role", "channel", "enrollment_id"):
        if field in payload:
            revoke |= field in ("role", "channel") and payload[field] != getattr(user, field)
            setattr(user, field, payload[field])
    if "email" in payload and payload["email"] != user.email:
        if db.query(User).filter(func.lower(User.email) == str(payload["email"]).lower()).first():
            raise HTTPException(status_code=400, detail="Email already exists")
        user.email = payload["email"]
    if payload.get("password"):
        user.password_hash = _hash(payload["password"])
        revoke = True
    if revoke:  # tokens carry role and channel: issued ones must not outlive a change
        user.token_version = (user.token_version or 0) + 1
    db.commit()
    return user_row(user)


@app.delete("/users/{user_id}")
def deactivate_user(user_id: int, who: Caller = Depends(gateway_admin), db: Session = Depends(get_db)) -> dict:
    """Deactivate a user and sign them out everywhere (admins only)."""
    user = _user(db, user_id)
    user.active = 0
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    return {"ok": True}


@app.post("/users/{user_id}/activate")
def activate_user(user_id: int, who: Caller = Depends(gateway_admin), db: Session = Depends(get_db)) -> dict:
    """Reactivate a user (admins only)."""
    _user(db, user_id).active = 1
    db.commit()
    return {"ok": True}


# ── Teams and channels ───────────────────────────────────────────────────────
class TeamCreate(BaseModel):
    """Request body for creating a team."""
    name: str
    channel: str = "HSBC"
    description: str = ""


@app.get("/teams")
def list_teams(who: Caller = Depends(gateway_admin), db: Session = Depends(get_db)) -> List[dict]:
    """List all teams (admins only)."""
    return [team_out(t) for t in db.query(Team).all()]


@app.post("/teams")
def create_team(payload: TeamCreate, who: Caller = Depends(gateway_admin), db: Session = Depends(get_db)) -> dict:
    """Create a team with a unique name (admins only)."""
    if db.query(Team).filter(Team.name == payload.name).first():
        raise HTTPException(status_code=400, detail="A team with this name already exists")
    team = Team(**payload.model_dump())
    db.add(team)
    db.commit()
    return team_out(team)


@app.delete("/teams/{team_id}")
def delete_team(team_id: int, who: Caller = Depends(gateway_admin), db: Session = Depends(get_db)) -> dict:
    """Delete a team; its members stay (admins only)."""
    team = db.get(Team, team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    team.members.clear()
    db.delete(team)
    db.commit()
    return {"status": "success"}


@app.put("/teams/{team_id}/members")
def set_members(team_id: int, user_ids: List[int] = Body(...), who: Caller = Depends(gateway_admin),
                db: Session = Depends(get_db)) -> dict:
    """Replace a team's members with the given users (admins only)."""
    team = db.get(Team, team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    team.members = db.query(User).filter(User.id.in_(user_ids)).all()
    db.commit()
    return {"status": "success", "members_count": len(team.members)}


@app.get("/channels")
def list_channels(who: Caller = Depends(via_gateway), db: Session = Depends(get_db)) -> dict:
    """List the sales channel names."""
    return {"channels": [c.name for c in db.query(SalesChannel).all()]}


@app.post("/channels")
def add_channel(payload: Dict[str, Any] = Body(...), who: Caller = Depends(gateway_admin), db: Session = Depends(get_db)):
    """Add a sales channel if it does not exist yet (admins only)."""
    name = str(payload.get("name", "")).strip()
    if name and not db.query(SalesChannel).filter(SalesChannel.name == name).first():
        db.add(SalesChannel(name=name))
        db.commit()
    return {"success": True}


@app.delete("/channels/{name}")
def delete_channel(name: str, who: Caller = Depends(gateway_admin), db: Session = Depends(get_db)):
    """Delete a sales channel by name (admins only)."""
    channel = db.query(SalesChannel).filter(SalesChannel.name == name).first()
    if channel:
        db.delete(channel)
        db.commit()
    return {"success": True}
