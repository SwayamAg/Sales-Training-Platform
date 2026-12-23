"""Drop the tables training.db no longer owns, once their new owners hold the data.

core-auth-service, assessment-engine and roleplay-service each copied their tables out of
training.db on first start (common/legacy.py). The copies left behind are unread. This removes
them, but only after checking, for every table, that its owner:
  - has its own database with the one-time import recorded (service_meta 'legacy_import_v1'), and
  - holds at least as many rows as training.db does (per attempt type, for the shared table).

A dry run by default; nothing changes without --apply. With --apply, training.db is first copied to
training.db.bak-<timestamp> (SQLite backup API, so a running stack is fine), then the tables are
dropped. Stop the stack first if you can: it is not needed, but it avoids a busy database.

    python scripts/drop_legacy_tables.py            # what would be dropped, and why not if not
    python scripts/drop_legacy_tables.py --apply
"""
import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _owner_dbs():
    """The database file of each service that took over tables from training.db."""
    from microservices.assessment_engine.config import settings as engine
    from microservices.core_auth_service.config import settings as auth
    from microservices.roleplay_service.config import settings as roleplay
    path = lambda url: Path(url.replace("sqlite:///", "", 1)) if url.startswith("sqlite:///") else None  # noqa: E731
    return {"core-auth-service": path(auth.database_url), "assessment-engine": path(engine.database_url),
            "roleplay-service": path(roleplay.database_url)}


# training.db table -> [(owner, rows of training.db it took (SQL filter), its table)]
PLAN = {
    "users": [("core-auth-service", None, "users")],
    "teams": [("core-auth-service", None, "teams")],
    "team_members": [("core-auth-service", None, "team_members")],
    "sales_channels": [("core-auth-service", None, "sales_channels")],
    "assessments": [("assessment-engine", None, "assessments")],
    "attempts": [("assessment-engine", "attempt_type = 'assessment'", "attempts"),
                 ("roleplay-service", "attempt_type IN ('lead_roleplay', 'lead_practice')", "lead_calls")],
    "leads": [("roleplay-service", None, "leads")],
    "test_progress": [],  # no owner: the monolith's old test progress, dropped only while empty
}


def _count(con: sqlite3.Connection, table: str, where: str = None) -> int:
    """Number of rows in a table, optionally filtered."""
    return con.execute(f'SELECT COUNT(*) FROM "{table}"' + (f" WHERE {where}" if where else "")).fetchone()[0]


def _has_table(con: sqlite3.Connection, table: str) -> bool:
    """True when the database has this table."""
    return con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone() is not None


def check(legacy: Path, owners: dict) -> tuple:
    """([tables safe to drop], {table: reason it is kept})."""
    src = sqlite3.connect(f"file:{legacy.as_posix()}?mode=ro", uri=True)
    ready, kept, opened = [], {}, {}
    try:
        for table, takers in PLAN.items():
            if not _has_table(src, table):
                continue
            if not takers:
                if _count(src, table):
                    kept[table] = "has rows and no owner"
                else:
                    ready.append(table)
                continue
            problem = None
            for owner, where, owner_table in takers:
                db = owners.get(owner)
                if not db or not db.exists():
                    problem = f"{owner} has no database yet at {db} (start it once on this data)"
                    break
                con = opened.setdefault(owner, sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True))
                if not _has_table(con, "service_meta") or not con.execute(
                        "SELECT 1 FROM service_meta WHERE key = 'legacy_import_v1'").fetchone():
                    problem = f"{owner} has not recorded its import from training.db"
                    break
                theirs, ours = _count(con, owner_table), _count(src, table, where)
                if theirs < ours:
                    problem = f"{owner} holds {theirs} rows, training.db {ours}"
                    break
            if problem:
                kept[table] = problem
            else:
                ready.append(table)
    finally:
        src.close()
        for con in opened.values():
            con.close()
    return ready, kept


def apply(legacy: Path, tables: list) -> Path:
    """Back up training.db, then drop the given tables. Returns the backup path."""
    backup = legacy.with_name(f"{legacy.name}.bak-{datetime.now():%Y%m%d-%H%M%S}")
    src = sqlite3.connect(str(legacy), timeout=30)
    try:
        with sqlite3.connect(str(backup)) as dst:
            src.backup(dst)
        for table in tables:
            src.execute(f'DROP TABLE "{table}"')
        src.commit()
        src.execute("VACUUM")
    finally:
        src.close()
    return backup


def main(argv=None) -> int:
    """Report which legacy tables can be dropped; with --apply, back up and drop them."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--db", type=Path, default=ROOT / "training.db")
    parser.add_argument("--apply", action="store_true", help="back up training.db, then drop the tables")
    args = parser.parse_args(argv)
    ready, kept = check(args.db, _owner_dbs())
    for table in ready:
        print(f"  drop  {table}")
    for table, reason in kept.items():
        print(f"  keep  {table}: {reason}")
    if not ready:
        print("Nothing to drop.")
        return 0
    if not args.apply:
        print("Dry run: nothing changed. Run again with --apply to drop the tables above.")
        return 0
    backup = apply(args.db, ready)
    print(f"Dropped {len(ready)} table(s). Backup: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
