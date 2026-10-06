"""Gateway bookkeeping that belongs to no single service:
which pdf-service document holds each monolith policy's file, which render jobs
still need their result written back, and the state of upload auto-generation."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple


def _now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


class Links:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init(self) -> None:
        with self._connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS policy_documents (policy_id INTEGER PRIMARY KEY, document_id TEXT NOT NULL, linked_at TEXT NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS render_jobs (job_id TEXT PRIMARY KEY, asset_id INTEGER NOT NULL, synced INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS auto_runs (policy_id INTEGER PRIMARY KEY, status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL)")

    # policy -> pdf-service document
    def document_for(self, policy_id: int) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute("SELECT document_id FROM policy_documents WHERE policy_id = ?", (policy_id,)).fetchone()
        return row["document_id"] if row else None

    def link_document(self, policy_id: int, document_id: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO policy_documents VALUES (?, ?, ?)", (policy_id, document_id, _now()))

    # renders whose result must be copied into the monolith's asset
    def track_render(self, job_id: str, asset_id: int) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO render_jobs (job_id, asset_id, created_at) VALUES (?, ?, ?)", (job_id, asset_id, _now()))

    def pending_renders(self) -> List[Tuple[str, int]]:
        with self._connect() as conn:
            return [(r["job_id"], r["asset_id"]) for r in conn.execute("SELECT job_id, asset_id FROM render_jobs WHERE synced = 0")]

    def mark_synced(self, job_id: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE render_jobs SET synced = 1 WHERE job_id = ?", (job_id,))

    # upload auto-generation
    def set_auto_run(self, policy_id: int, status: str, detail: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO auto_runs VALUES (?, ?, ?, ?)", (policy_id, status, json.dumps(detail), _now()))

    def auto_run(self, policy_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM auto_runs WHERE policy_id = ?", (policy_id,)).fetchone()
        return {**dict(row), "detail": json.loads(row["detail"])} if row else None
