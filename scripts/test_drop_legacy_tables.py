"""Tests for scripts/drop_legacy_tables.py, on a temporary copy of training.db.

    python -m pytest scripts/test_drop_legacy_tables.py
"""
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="drop_legacy_test_"))
shutil.copy(ROOT / "training.db", TMP / "training.db")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from fastapi.testclient import TestClient  # noqa: E402

import drop_legacy_tables as tool  # noqa: E402
from microservices.testkit import use_temp_databases  # noqa: E402

LEGACY = TMP / "training.db"
OWNERS = {"core-auth-service": TMP / "auth.db", "assessment-engine": TMP / "assessment.db",
          "roleplay-service": TMP / "roleplay.db"}


def tables(db: Path) -> set:
    """The table names in a database."""
    con = sqlite3.connect(db)
    try:
        return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    finally:
        con.close()


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    """Delete the temporary folder after the tests."""
    yield
    shutil.rmtree(TMP, ignore_errors=True)


def test_nothing_is_dropped_before_the_owners_have_imported(monkeypatch, capsys):
    """Nothing is dropped before the services have copied their tables, and a dry run changes nothing."""
    ready, kept = tool.check(LEGACY, OWNERS)
    assert {"users", "teams", "assessments", "leads"} <= set(kept)
    assert all("no database yet" in reason for reason in kept.values())
    monkeypatch.setattr(tool, "_owner_dbs", lambda: OWNERS)
    before = tables(LEGACY)
    assert tool.main(["--db", str(LEGACY)]) == 0  # a dry run changes nothing, whatever is ready
    assert tables(LEGACY) == before and "Dry run" in capsys.readouterr().out


def test_drops_only_what_the_owners_hold_after_a_backup():
    """Only tables the services hold are dropped, after a backup."""
    use_temp_databases(TMP, LEGACY)
    from microservices.assessment_engine.main import app as engine_app
    from microservices.core_auth_service.main import app as auth_app
    from microservices.roleplay_service.main import app as roleplay_app
    from microservices.common import skills
    skills.transport = None
    with TestClient(auth_app), TestClient(engine_app), TestClient(roleplay_app):
        pass  # start-up runs each one-time import

    # an owner that lost rows keeps its table in training.db
    con = sqlite3.connect(OWNERS["roleplay-service"])
    con.execute("DELETE FROM leads WHERE id = (SELECT MAX(id) FROM leads)")
    con.commit()
    con.close()
    ready, kept = tool.check(LEGACY, OWNERS)
    assert "leads" in kept and "holds" in kept["leads"]
    assert {"users", "teams", "team_members", "sales_channels", "assessments", "attempts"} <= set(ready)

    before = tables(LEGACY)
    backup = tool.apply(LEGACY, ready)
    after = tables(LEGACY)
    assert not set(ready) & after and "leads" in after
    assert {"policies", "uploaded_files", "learning_assets", "user_progress"} <= after  # still the monolith's
    assert tables(backup) == before, "the backup is the database as it was"
