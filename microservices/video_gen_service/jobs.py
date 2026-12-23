"""Render job queue persisted in SQLite.

Takes its database path explicitly because render workers run in separate processes
(spawned on Windows) that must not depend on the API process's in-memory settings."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

ACTIVE = ("queued", "running")


def _now() -> str:
    """Current UTC time as an ISO string ending in Z."""
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


class JobStore: #SAM
    """The render job queue (render_jobs in video_service.db), shared by the API and the worker processes."""
    def __init__(self, db_path: Path):
        """Remember where the database file is; init() creates the table."""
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
        # render_jobs (was jobs): the render queue (kind "render"). asset_id is the monolith learning_assets row the MP4 is for;
        # payload is the render input, progress / result / error what the worker reports.
        """Create the render_jobs table (renaming the older 'jobs' table first if needed)."""
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")  # API and worker processes write concurrently
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if "jobs" in tables and "render_jobs" not in tables:  # renamed: "jobs" did not say what they were
                conn.execute("ALTER TABLE jobs RENAME TO render_jobs")
                conn.execute("DROP INDEX IF EXISTS idx_jobs_status")
                conn.execute("DROP INDEX IF EXISTS idx_jobs_asset")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS render_jobs (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL DEFAULT 'render',
                    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
                    asset_id INTEGER,
                    output_name TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    progress TEXT NOT NULL DEFAULT '{}',
                    result TEXT,
                    error TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_render_jobs_status ON render_jobs(status, created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_render_jobs_asset ON render_jobs(asset_id)")

    @staticmethod
    def _row(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
        """Turn a job row into a dict, parsing its JSON columns."""
        if row is None:
            return None
        d = dict(row)
        d["payload"] = json.loads(d["payload"])
        d["progress"] = json.loads(d["progress"] or "{}")
        d["result"] = json.loads(d["result"]) if d["result"] else None
        return d

    def create(self, payload: Dict[str, Any], output_name: Optional[str], asset_id: Optional[int]) -> Dict[str, Any]:
        """Queue a render job and return it."""
        job_id = uuid.uuid4().hex
        name = output_name or f"video-{job_id}.mp4"
        total = len(payload.get("scenes") or [])
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO render_jobs (id, status, asset_id, output_name, payload, progress, created_at) "
                "VALUES (?, 'queued', ?, ?, ?, ?, ?)",
                (job_id, asset_id, name, json.dumps(payload), json.dumps({"stage": "queued", "scenes_done": 0, "scenes_total": total}), _now()))
        return self.get(job_id)

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Return a job by id, or None."""
        with self._connect() as conn:
            return self._row(conn.execute("SELECT * FROM render_jobs WHERE id = ?", (job_id,)).fetchone())

    def list(self, status: Optional[str] = None, asset_id: Optional[int] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """List jobs, newest first, optionally by status or asset."""
        where, params = [], []
        if status:
            where.append("status = ?")
            params.append(status)
        if asset_id is not None:
            where.append("asset_id = ?")
            params.append(asset_id)
        sql = f"SELECT * FROM render_jobs {'WHERE ' + ' AND '.join(where) if where else ''} ORDER BY created_at DESC, rowid DESC LIMIT ?"
        with self._connect() as conn:
            return [self._row(r) for r in conn.execute(sql, params + [limit]).fetchall()]

    def active_for_output(self, output_name: str) -> Optional[Dict[str, Any]]:
        """A queued or running job that will write this file, so duplicate requests can reuse it."""
        with self._connect() as conn:
            return self._row(conn.execute(
                "SELECT * FROM render_jobs WHERE output_name = ? AND status IN ('queued', 'running') ORDER BY created_at LIMIT 1",
                (output_name,)).fetchone())

    def claim_next(self) -> Optional[Dict[str, Any]]: #SAM
        """Take the oldest queued job and mark it running, or return None if there is none."""
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT id FROM render_jobs WHERE status = 'queued' ORDER BY created_at, rowid LIMIT 1").fetchone()
            if not row:
                return None
            conn.execute("UPDATE render_jobs SET status = 'running', started_at = ?, attempts = attempts + 1 WHERE id = ?",
                         (_now(), row["id"]))
        return self.get(row["id"])

    def set_progress(self, job_id: str, progress: Dict[str, Any]) -> None:
        """Save a running job's progress."""
        with self._connect() as conn:
            conn.execute("UPDATE render_jobs SET progress = ? WHERE id = ?", (json.dumps(progress), job_id))

    def finish(self, job_id: str, status: str, result: Optional[Dict[str, Any]] = None, error: Optional[str] = None) -> None:
        """Record how a running job ended (a stopped job keeps its 'cancelled' status)."""
        with self._connect() as conn:
            conn.execute("UPDATE render_jobs SET status = ?, result = ?, error = ?, finished_at = ? WHERE id = ? AND status = 'running'",
                         (status, json.dumps(result) if result else None, error, _now(), job_id))

    def cancel(self, job_id: str) -> bool:
        """Stop a queued or running render (the admin's Stop button). A queued job never starts; a running
        one sees the 'cancelled' status at its next check (stopping.py) and kills its tools. finish()
        only updates running jobs, so a render that ends anyway cannot overwrite the cancellation."""
        with self._connect() as conn:
            cur = conn.execute("UPDATE render_jobs SET status = 'cancelled', error = 'Stopped by an admin', finished_at = ? "
                               "WHERE id = ? AND status IN ('queued', 'running')", (_now(), job_id))
            return cur.rowcount == 1

    def status(self, job_id: str) -> Optional[str]:
        """A job's status, or None if it does not exist."""
        with self._connect() as conn:
            row = conn.execute("SELECT status FROM render_jobs WHERE id = ?", (job_id,)).fetchone()
            return row["status"] if row else None

    def requeue_interrupted(self, max_attempts: int = 3) -> int:
        """After a restart, jobs left 'running' were killed mid-render: retry them, up to max_attempts."""
        with self._connect() as conn:
            conn.execute("UPDATE render_jobs SET status = 'failed', error = 'Interrupted too many times', finished_at = ? "
                         "WHERE status = 'running' AND attempts >= ?", (_now(), max_attempts))
            return conn.execute("UPDATE render_jobs SET status = 'queued', started_at = NULL WHERE status = 'running'").rowcount

    def counts(self) -> Dict[str, int]:
        """How many jobs there are in each status."""
        with self._connect() as conn:
            return {r["status"]: r["n"] for r in conn.execute("SELECT status, COUNT(*) AS n FROM render_jobs GROUP BY status")}
