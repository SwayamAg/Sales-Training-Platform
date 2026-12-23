"""core-auth-service verification suite.

Runs on its own temporary database, imported from a temporary copy of training.db (the real
data is never touched). Covers sign-in (SEC-03 hashing, SEC-04 expiring tokens, SEC-09 rate
limits, BUG-28), token checks for the gateway, and the user / team / channel routes.

    python -m pytest microservices/core_auth_service/test_service.py
"""
import hashlib
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="core_auth_test_"))
shutil.copy(ROOT / "training.db", TMP / "training.db")
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from microservices.core_auth_service import seed, tokens  # noqa: E402
from microservices.core_auth_service.config import settings  # noqa: E402
from microservices.core_auth_service.main import app, limiter  # noqa: E402
from microservices.core_auth_service.models import Base, SalesChannel, Team, User  # noqa: E402
from microservices.core_auth_service.passwords import hash_password, verify_password  # noqa: E402
from microservices.testkit import as_user, auth_db, people, use_temp_databases  # noqa: E402

SERVICE = {"X-Internal-Token": tokens.internal_token()}


@pytest.fixture(scope="module")
def ctx():
    """Start core-auth-service on a temporary database, with an admin and two learners."""
    use_temp_databases(TMP, TMP / "training.db")
    with TestClient(app) as client:
        admin, learners = people(2)
        yield {"c": client, "admin": {**SERVICE, **as_user(admin, "admin")},
               "learner": {**SERVICE, **as_user(learners[0], "sales")},
               "admin_id": admin[0], "learner_id": learners[0][0], "other_id": learners[1][0],
               "learner_channel": learners[0][1]}
    shutil.rmtree(TMP, ignore_errors=True)


@pytest.fixture(autouse=True)
def fresh_limits():
    """Clear the login limits before and after each test."""
    limiter.reset()
    yield
    limiter.reset()


def make_user(ctx, email: str, password: str = "Secret-123", **extra) -> int:
    """Create a user as the admin and return their id."""
    res = ctx["c"].post("/users", headers=ctx["admin"], json={"name": "Test Rep", "email": email, "password": password,
                                                             "channel": "HSBC", **extra})
    assert res.status_code == 200, res.text
    return res.json()["id"]


def login(ctx, email: str, password: str, **extra):
    """Try to sign in and return the response."""
    return ctx["c"].post("/auth/login", json={"email": email, "password": password, **extra})


def verify(ctx, token: str):
    """Verify a token as the gateway does and return the response."""
    return ctx["c"].post("/auth/verify", headers=SERVICE, json={"token": token})


# ── Data ─────────────────────────────────────────────────────────────────────
def test_users_teams_and_channels_were_imported(ctx):
    """Users, teams, members and channels are copied from training.db on first start."""
    legacy = sqlite3.connect(TMP / "training.db")
    try:
        users = legacy.execute("SELECT id, email, password_hash FROM users").fetchall()
        members = set(legacy.execute("SELECT user_id, team_id FROM team_members").fetchall())
        teams = legacy.execute("SELECT COUNT(*) FROM teams").fetchone()[0]
    finally:
        legacy.close()
    db = auth_db()
    try:
        imported = {u.id: (u.email, u.password_hash) for u in db.query(User)}
        assert all(imported.get(uid) == (email, pw) for uid, email, pw in users)
        assert db.query(Team).count() >= teams
        assert members <= {(u.id, t.id) for t in db.query(Team) for u in t.members}
        assert db.query(SalesChannel).count() >= 1
    finally:
        db.close()


def test_a_new_install_seeds_random_passwords(tmp_path, monkeypatch):
    """SEC-11: the monolith seeded passwords hardcoded in the (public) source."""
    monkeypatch.setattr(settings, "seed_credentials_path", tmp_path / "seed_credentials.txt")
    engine = create_engine(f"sqlite:///{(tmp_path / 'fresh.db').as_posix()}")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    try:
        seed.seed_if_empty(db)
        users = {u.email: u for u in db.query(User)}
        assert set(users) == {"aarav.sales@example.com", "meera.rm@example.com", "admin@gmail.com"}
        assert {c.name for c in db.query(SalesChannel)} >= {"HSBC", "Canara"}
        written = dict(line.split("  ") for line in settings.seed_credentials_path.read_text(encoding="utf-8").splitlines()[1:])
        assert {"Hsbc@123", "sales123"}.isdisjoint(written.values())
        for email, user in users.items():
            assert user.password_hash.startswith("scrypt$") and verify_password(written[email], user.password_hash)[0]
    finally:
        db.close()


# ── Passwords (SEC-03) ───────────────────────────────────────────────────────
def test_password_hashes_are_salted_scrypt():
    """Passwords are hashed with salted scrypt, and bad input never verifies."""
    first, second = hash_password("same", 2 ** 10, 8, 1), hash_password("same", 2 ** 10, 8, 1)
    assert first != second and first.startswith("scrypt$1024$8$1$")
    assert verify_password("same", first) == (True, False)
    assert verify_password("other", first) == (False, False)
    assert verify_password("", first) == (False, False)
    assert verify_password("same", "scrypt$broken") == (False, False)
    assert verify_password("same", "") == (False, False)


def test_monolith_hash_is_upgraded_at_login(ctx):
    """An old SHA-256 hash still works once and is replaced with scrypt."""
    user_id = make_user(ctx, "legacy.hash@example.com")
    db = auth_db()
    try:  # as the monolith stored it: unsalted SHA-256
        db.get(User, user_id).password_hash = hashlib.sha256(b"canara-training::Old-Pass-1").hexdigest()
        db.commit()
    finally:
        db.close()
    assert login(ctx, "legacy.hash@example.com", "wrong").status_code == 401
    assert login(ctx, "legacy.hash@example.com", "Old-Pass-1").status_code == 200
    db = auth_db()
    try:
        assert db.get(User, user_id).password_hash.startswith("scrypt$")
    finally:
        db.close()
    assert login(ctx, "legacy.hash@example.com", "Old-Pass-1").status_code == 200


# ── Sign-in ──────────────────────────────────────────────────────────────────
def test_login_returns_a_token_and_the_user(ctx):
    """Login returns a token that verifies, and the user without secrets."""
    make_user(ctx, "login.rep@example.com", enrollment_id="EMP7001")
    res = login(ctx, "Login.Rep@Example.com", "Secret-123")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["user"]["email"] == "login.rep@example.com" and "password_hash" not in body["user"]
    assert "token_version" not in body["user"] and body["user"]["team_ids"] == []
    who = verify(ctx, body["token"])
    assert who.status_code == 200
    assert who.json()["id"] == body["user"]["id"] and who.json()["role"] == "sales"
    assert 0 < who.json()["seconds_left"] <= settings.token_hours * 3600
    # enrollment id is an extra check, never a replacement for the password
    assert login(ctx, "login.rep@example.com", "Secret-123", enrollment_id="emp7001").status_code == 200
    assert login(ctx, "login.rep@example.com", "Secret-123", enrollment_id="EMP0000").status_code == 401


def test_login_always_needs_the_password(ctx):
    """BUG-28: email + enrollment ID (sequential, e.g. ADM0001) used to sign in with no password at all."""
    db = auth_db()
    try:
        admin = db.get(User, ctx["admin_id"])
        email, enrollment = admin.email, admin.enrollment_id
    finally:
        db.close()
    for body in ({"email": email, "enrollment_id": enrollment}, {"email": email, "enrollment_id": "x"}, {"email": email}):
        assert ctx["c"].post("/auth/login", json=body).status_code == 401


def test_failures_look_the_same(ctx):
    """Unknown email and wrong password get the same answer."""
    make_user(ctx, "same.message@example.com")
    unknown = login(ctx, "nobody.here@example.com", "Secret-123")
    wrong = login(ctx, "same.message@example.com", "nope")
    assert unknown.status_code == wrong.status_code == 401 and unknown.json() == wrong.json()


def test_inactive_users_cannot_sign_in(ctx):
    """Deactivated users cannot sign in until reactivated."""
    user_id = make_user(ctx, "inactive.rep@example.com")
    assert ctx["c"].delete(f"/users/{user_id}", headers=ctx["admin"]).status_code == 200
    assert login(ctx, "inactive.rep@example.com", "Secret-123").status_code == 401
    assert ctx["c"].post(f"/users/{user_id}/activate", headers=ctx["admin"]).status_code == 200
    assert login(ctx, "inactive.rep@example.com", "Secret-123").status_code == 200


# ── Rate limits (SEC-09) ─────────────────────────────────────────────────────
def test_repeated_failures_lock_the_email(ctx):
    """Too many failures lock that email for a while, not other accounts."""
    make_user(ctx, "locked.rep@example.com")
    for _ in range(settings.login_email_failures):
        assert login(ctx, "locked.rep@example.com", "guess").status_code == 401
    blocked = login(ctx, "locked.rep@example.com", "Secret-123")  # even the right password, for now
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0
    assert login(ctx, "login.rep@example.com", "Secret-123").status_code == 200  # other accounts unaffected


def test_a_success_clears_the_failures(ctx):
    """A successful login resets the failure count."""
    make_user(ctx, "clears.rep@example.com")
    for _ in range(settings.login_email_failures - 1):
        login(ctx, "clears.rep@example.com", "guess")
    assert login(ctx, "clears.rep@example.com", "Secret-123").status_code == 200
    assert login(ctx, "clears.rep@example.com", "guess").status_code == 401  # counting starts again


def test_one_address_cannot_spray_many_accounts(ctx):
    """One IP trying many accounts gets limited; other IPs do not."""
    c = ctx["c"]
    statuses = [c.post("/auth/login", headers={"X-Forwarded-For": "203.0.113.9"},
                       json={"email": f"spray{i}@example.com", "password": "x"}).status_code
                for i in range(settings.login_ip_attempts + 1)]
    assert statuses[:-1] == [401] * settings.login_ip_attempts and statuses[-1] == 429
    other = c.post("/auth/login", headers={"X-Forwarded-For": "203.0.113.10"},
                   json={"email": "login.rep@example.com", "password": "Secret-123"})
    assert other.status_code == 200


# ── Tokens (SEC-04) ──────────────────────────────────────────────────────────
def test_verify_rejects_bad_tokens(ctx):
    """Tampered, malformed and old-format tokens are refused."""
    token = login(ctx, "login.rep@example.com", "Secret-123").json()["token"]
    assert verify(ctx, token[:-2] + ("A" if token[-2] != "A" else "B") + token[-1]).status_code == 401
    assert verify(ctx, "not-a-token").status_code == 401
    # the monolith's old "id:role.signature" tokens are not accepted
    assert verify(ctx, f"{ctx['admin_id']}:admin.abc123").status_code == 401
    assert ctx["c"].post("/auth/verify", json={"token": token}).status_code == 403  # service route


def test_tokens_expire(ctx, monkeypatch):
    """Expired tokens are refused."""
    db = auth_db()
    try:
        user = db.get(User, ctx["learner_id"])
        monkeypatch.setattr(settings, "token_hours", -1 / 60)  # issued already a minute expired
        expired = tokens.issue(user)
    finally:
        db.close()
    assert verify(ctx, expired).status_code == 401


def test_changes_revoke_issued_tokens(ctx):
    """Changing a user's role, channel, email or password, or deactivating them, revokes their tokens."""
    c, h = ctx["c"], ctx["admin"]
    user_id = make_user(ctx, "revoke.rep@example.com")

    def fresh():
        """Sign in again and return a token that verifies."""
        token = login(ctx, "revoke.rep@example.com", "Secret-123").json()["token"]
        assert verify(ctx, token).status_code == 200
        return token

    token = fresh()
    assert c.put(f"/users/{user_id}", headers=h, json={"branch": "Pune"}).status_code == 200
    assert verify(ctx, token).status_code == 200  # harmless edits keep the session
    assert c.put(f"/users/{user_id}", headers=h, json={"role": "admin"}).status_code == 200
    assert verify(ctx, token).status_code == 401
    token = fresh()
    assert c.put(f"/users/{user_id}", headers=h, json={"channel": "Canara"}).status_code == 200
    assert verify(ctx, token).status_code == 401
    token = fresh()
    assert c.put(f"/users/{user_id}", headers=h, json={"password": "New-Pass-2"}).status_code == 200
    assert verify(ctx, token).status_code == 401
    assert login(ctx, "revoke.rep@example.com", "Secret-123").status_code == 401
    token = login(ctx, "revoke.rep@example.com", "New-Pass-2").json()["token"]
    assert c.delete(f"/users/{user_id}", headers=h).status_code == 200
    assert verify(ctx, token).status_code == 401


# ── Who may call ─────────────────────────────────────────────────────────────
def test_routes_need_the_service_token_and_an_admin(ctx):
    """Routes need the gateway's service token, and admin routes need an admin."""
    c = ctx["c"]
    assert c.get("/health").status_code == 200
    me = as_user((ctx["admin_id"], "HSBC"), "admin")
    for method, path in (("GET", "/users"), ("GET", "/teams"), ("GET", "/channels"), ("GET", "/export/bootstrap"),
                         ("GET", "/internal/users"), ("POST", "/internal/users/resolve")):
        assert c.request(method, path, headers=me, json={}).status_code == 403, path  # identity alone: not the gateway
    assert c.get("/users", headers=SERVICE).status_code == 401  # the gateway always says who is calling
    for method, path in (("GET", "/users"), ("POST", "/users"), ("PUT", f"/users/{ctx['other_id']}"),
                         ("DELETE", f"/users/{ctx['other_id']}"), ("POST", "/teams"), ("POST", "/channels"),
                         ("DELETE", "/channels/HSBC")):
        assert c.request(method, path, headers=ctx["learner"], json={}).status_code == 403, path
    assert c.get("/channels", headers=ctx["learner"]).status_code == 200


# ── Users, teams and channels ────────────────────────────────────────────────
def test_user_management(ctx):
    """Users can be listed, created, updated and deactivated."""
    c, h = ctx["c"], ctx["admin"]
    user_id = make_user(ctx, "managed.rep@example.com", branch="Delhi")
    assert c.post("/users", headers=h, json={"name": "Dup", "email": "MANAGED.rep@example.com"}).status_code == 400
    listed = c.get("/users", headers=h).json()
    row = next(u for u in listed if u["id"] == user_id)
    assert row["branch"] == "Delhi" and "password_hash" not in row and "token_version" not in row
    assert listed[0]["id"] == max(u["id"] for u in listed)  # newest first, as before
    updated = c.put(f"/users/{user_id}", headers=h, json={"name": "Renamed", "email": "renamed.rep@example.com"})
    assert updated.status_code == 200 and updated.json()["name"] == "Renamed"
    assert c.put(f"/users/{user_id}", headers=h, json={"email": "login.rep@example.com"}).status_code == 400
    assert c.put("/users/999999", headers=h, json={"name": "x"}).status_code == 404


def test_team_lifecycle_and_learner_resolution(ctx):
    """Teams can be managed, and learner lookup skips inactive users."""
    c, h = ctx["c"], ctx["admin"]
    res = c.post("/teams", json={"name": "Auth Test Team", "channel": "HSBC"}, headers=h)
    assert res.status_code == 200, res.text
    team_id = res.json()["id"]
    assert c.post("/teams", json={"name": "Auth Test Team"}, headers=h).status_code == 400
    assert any(t["id"] == team_id for t in c.get("/teams", headers=h).json())
    inactive = make_user(ctx, "team.inactive@example.com")
    members = c.put(f"/teams/{team_id}/members", json=[ctx["learner_id"], inactive], headers=h)  # bare list, as app.js sends
    assert members.status_code == 200 and members.json()["members_count"] == 2
    c.delete(f"/users/{inactive}", headers=h)

    def resolve(**query):
        """Return the user ids that match the query."""
        return c.post("/internal/users/resolve", headers=SERVICE, json=query).json()["user_ids"]

    assert resolve(team_id=team_id) == [ctx["learner_id"]]  # inactive members are left out
    assert resolve(user_ids=[ctx["other_id"], 999999, ctx["other_id"]]) == [ctx["other_id"]]
    channel = resolve(channel=ctx["learner_channel"])
    assert ctx["learner_id"] in channel and ctx["admin_id"] not in channel
    assert resolve() == []
    assert c.delete(f"/teams/{team_id}", headers=h).status_code == 200
    assert c.delete(f"/teams/{team_id}", headers=h).status_code == 404


def test_channels(ctx):
    """Channels can be added (idempotently), listed and deleted."""
    c, h = ctx["c"], ctx["admin"]
    assert c.post("/channels", json={"name": "Auth Test Channel"}, headers=h).status_code == 200
    assert c.post("/channels", json={"name": "Auth Test Channel"}, headers=h).status_code == 200  # idempotent
    names = c.get("/channels", headers=ctx["learner"]).json()["channels"]
    assert names.count("Auth Test Channel") == 1
    assert c.delete("/channels/Auth Test Channel", headers=h).status_code == 200
    assert "Auth Test Channel" not in c.get("/channels", headers=h).json()["channels"]


def test_bootstrap_part_shows_learners_only_themselves(ctx):
    """BUG-09: every learner used to receive every user's record."""
    c = ctx["c"]
    learner = c.get("/export/bootstrap", headers=ctx["learner"]).json()
    assert [u["id"] for u in learner["users"]] == [ctx["learner_id"]]
    assert "password_hash" not in learner["users"][0] and learner["channels"]
    admin = c.get("/export/bootstrap", headers=ctx["admin"]).json()
    assert len(admin["users"]) > 1 and isinstance(admin["teams"], list)


def test_counters_other_services_update(ctx):
    """Other services can update skill scores and violation counts."""
    c, uid = ctx["c"], ctx["other_id"]
    assert c.put(f"/internal/users/{uid}/skills", headers=SERVICE, json={"empathy_score": 7.5}).status_code == 200
    before = c.get(f"/internal/users/{uid}", headers=SERVICE).json()
    assert before["empathy_score"] == 7.5
    count = c.post(f"/internal/users/{uid}/violation", headers=SERVICE).json()["cheat_count"]
    assert count == (before["cheat_count"] or 0) + 1
    assert any(u["id"] == uid for u in c.get("/internal/users", headers=SERVICE).json())
    assert c.get("/internal/users/999999", headers=SERVICE).status_code == 404
