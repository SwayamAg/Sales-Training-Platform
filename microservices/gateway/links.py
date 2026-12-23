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
    """Current UTC time as an ISO string ending in Z."""
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


class Links:
    """The gateway's own SQLite store (gateway.db): links between services that no single service owns."""
    def __init__(self, db_path: Path):
        """Remember where the database file is; init() creates the tables."""
        self.db_path = Path(db_path)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a connection, commit when the block succeeds, and always close it."""
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init(self) -> None:
        # policy_documents: monolith policy id -> pdf-service document id (a hex string).
        # render_writebacks (was render_jobs): video-service render jobs whose MP4 still has to be written
        #   into the monolith's learning_assets row (asset_id); synced = 1 once done.
        # generation_runs (was auto_runs): the latest video/question generation run of each policy; detail is
        #   its JSON progress.
        # FUTURE: runs live in this process (see interrupt_auto_runs). A job queue such as Redis + RQ/Arq
        # would let a run survive a restart and run on another machine.
        """Create the tables, renaming them from their older names first if needed."""
        with self._connect() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            for old, new in (("render_jobs", "render_writebacks"), ("auto_runs", "generation_runs")):
                if old in tables and new not in tables:
                    conn.execute(f"ALTER TABLE {old} RENAME TO {new}")
            conn.execute("CREATE TABLE IF NOT EXISTS policy_documents (policy_id INTEGER PRIMARY KEY, document_id TEXT NOT NULL, linked_at TEXT NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS render_writebacks (job_id TEXT PRIMARY KEY, asset_id INTEGER NOT NULL, synced INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS generation_runs (policy_id INTEGER PRIMARY KEY, status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL)")
            # remedial_lessons: one learner's personal revision lesson for one test attempt (assessment-engine
            # attempt id): the lesson text (JSON) and the video-gen-service render job making its video.
            conn.execute("CREATE TABLE IF NOT EXISTS remedial_lessons (attempt_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, "
                         "job_id TEXT, output_name TEXT, lesson TEXT NOT NULL, created_at TEXT NOT NULL)")

    # policy -> pdf-service document
    def document_for(self, policy_id: int) -> Optional[str]:
        """Return the pdf-service document id for a monolith policy id, or None."""
        with self._connect() as conn:
            row = conn.execute("SELECT document_id FROM policy_documents WHERE policy_id = ?", (policy_id,)).fetchone()
        return row["document_id"] if row else None

    def link_document(self, policy_id: int, document_id: str) -> None:
        """Remember which pdf-service document holds a policy."""
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO policy_documents VALUES (?, ?, ?)", (policy_id, document_id, _now()))

    # renders whose result must be copied into the monolith's asset
    def track_render(self, job_id: str, asset_id: int) -> None:
        """Remember a render job so its result is copied to the asset when it ends."""
        with self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO render_writebacks (job_id, asset_id, created_at) VALUES (?, ?, ?)", (job_id, asset_id, _now()))

    def pending_renders(self) -> List[Tuple[str, int]]:
        """Return (job_id, asset_id) for each render whose result has not been copied yet."""
        with self._connect() as conn:
            return [(r["job_id"], r["asset_id"]) for r in conn.execute("SELECT job_id, asset_id FROM render_writebacks WHERE synced = 0")]

    def mark_synced(self, job_id: str) -> None:
        """Mark a render job's result as copied."""
        with self._connect() as conn:
            conn.execute("UPDATE render_writebacks SET synced = 1 WHERE job_id = ?", (job_id,))

    # upload auto-generation
    def set_auto_run(self, policy_id: int, status: str, detail: Dict[str, Any]) -> None:
        """Save the status and progress of a policy's latest generation run."""
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO generation_runs VALUES (?, ?, ?, ?)", (policy_id, status, json.dumps(detail), _now()))

    def auto_run(self, policy_id: int) -> Optional[Dict[str, Any]]:
        """Return a policy's latest generation run with its progress, or None."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM generation_runs WHERE policy_id = ?", (policy_id,)).fetchone()
        return {**dict(row), "detail": json.loads(row["detail"])} if row else None

    def auto_runs(self) -> Dict[int, Dict[str, Any]]:
        """Every product's latest generation run, keyed by policy id."""
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM generation_runs").fetchall()
        return {row["policy_id"]: {**dict(row), "detail": json.loads(row["detail"])} for row in rows}

    def forget_policy(self, policy_id: int) -> None:
        """Drop a deleted policy's rows. The monolith reuses the id of a deleted policy for the next one
        (plain SQLite INTEGER PRIMARY KEY), so leftover rows would be read as the new product's."""
        with self._connect() as conn:
            conn.execute("DELETE FROM policy_documents WHERE policy_id = ?", (policy_id,))
            conn.execute("DELETE FROM generation_runs WHERE policy_id = ?", (policy_id,))

    def interrupt_auto_runs(self) -> int:
        """Runs live in this process: after a restart, a run still marked queued or running will never finish."""
        n = 0
        for policy_id, run in self.auto_runs().items():
            if run["status"] in ("queued", "running"):
                detail = run["detail"]
                detail.setdefault("errors", []).append("Generation stopped because the server restarted. Start it again.")
                self.set_auto_run(policy_id, "failed", detail)
                n += 1
        return n

    # attempt -> personal remedial lesson
    def remedial(self, attempt_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT attempt_id, user_id, job_id, output_name, lesson, created_at FROM remedial_lessons "
                               "WHERE attempt_id = ?", (attempt_id,)).fetchone()
        if not row:
            return None
        return {"attempt_id": row[0], "user_id": row[1], "job_id": row[2], "output_name": row[3],
                "lesson": json.loads(row[4]), "created_at": row[5]}

    def save_remedial(self, attempt_id: int, user_id: int, job_id: Optional[str], output_name: Optional[str],
                      lesson: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO remedial_lessons (attempt_id, user_id, job_id, output_name, lesson, created_at) "
                         "VALUES (?, ?, ?, ?, ?, ?)", (attempt_id, user_id, job_id, output_name, json.dumps(lesson), _now()))
