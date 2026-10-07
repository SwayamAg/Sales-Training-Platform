"""One-time copy of a service's tables out of the monolith's training.db into its own database.

Runs at service start-up. It copies only into empty tables and records that it ran, so it is
safe to repeat; training.db is opened read-only and left as it is."""
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

from sqlalchemy import Column, DateTime, MetaData, String, Table, insert, select, text
from sqlalchemy.engine import Engine

log = logging.getLogger(__name__)
_meta = MetaData()
service_meta = Table("service_meta", _meta, Column("key", String(80), primary_key=True), Column("value", String(400)))


def already_done(engine: Engine, key: str) -> bool:
    _meta.create_all(engine, checkfirst=True)
    with engine.connect() as conn:
        return conn.execute(select(service_meta.c.value).where(service_meta.c.key == key)).first() is not None


def mark_done(engine: Engine, key: str, value: str) -> None:
    with engine.begin() as conn:
        conn.execute(insert(service_meta).values(key=key, value=value))


def copy_table(legacy_db: Path, engine: Engine, table: Table, where: Optional[str] = None) -> int:
    """Copy rows of `table` (same name and columns) from the legacy SQLite file; ids are kept."""
    src = sqlite3.connect(f"file:{legacy_db.as_posix()}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    try:
        exists = src.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table.name,)).fetchone()
        if not exists:
            return 0
        legacy_columns = {r["name"] for r in src.execute(f"PRAGMA table_info({table.name})")}
        columns = [c.name for c in table.columns if c.name in legacy_columns]
        quoted = ", ".join(f'"{c}"' for c in columns)  # some columns are SQL keywords ("order")
        rows = src.execute(f'SELECT {quoted} FROM "{table.name}"' + (f" WHERE {where}" if where else "")).fetchall()
    finally:
        src.close()
    # raw sqlite3 returns stored datetimes as text; the target's DateTime columns need datetime objects
    stamps = [c.name for c in table.columns if isinstance(c.type, DateTime) and c.name in columns]
    records = []
    for r in rows:
        record = dict(r)
        for name in stamps:
            if isinstance(record[name], str):
                record[name] = datetime.fromisoformat(record[name])
        records.append(record)
    if records:
        with engine.begin() as conn:
            conn.execute(insert(table), records)
    return len(records)


def import_once(engine: Engine, legacy_db: Path, key: str, tables: Iterable) -> None:
    """tables: (Table, optional WHERE clause on the legacy table). Skipped when done before or when
    any target table already holds rows (a database that is already in use is never merged into)."""
    if already_done(engine, key):
        return
    tables = list(tables)
    with engine.connect() as conn:
        if any(conn.execute(text(f'SELECT 1 FROM "{t.name}" LIMIT 1')).first() for t, _ in tables):
            mark_done(engine, key, "skipped: target already had data")
            return
    if not legacy_db.is_file():
        mark_done(engine, key, "skipped: no legacy database")
        return
    counts = {t.name + (f" ({w})" if w else ""): copy_table(legacy_db, engine, t, w) for t, w in tables}
    mark_done(engine, key, f"imported from {legacy_db.name}: {counts}")
    log.info("Imported legacy rows from %s: %s", legacy_db, counts)
