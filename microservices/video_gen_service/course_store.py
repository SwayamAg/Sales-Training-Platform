"""Courses (one per document run) and their video scripts, in the service's SQLite database."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

COURSE_STATUSES = ("queued", "planning", "planned", "scripting", "reviewing", "done", "failed")
VIDEO_STATUSES = ("pending", "running", "succeeded", "needs_review", "failed")
JSON_FIELDS = {"plan", "review", "warnings", "request", "video_json", "audio_json", "plan_entry", "notes"}


def _now() -> str:
    """Current UTC time as an ISO string ending in Z."""
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


class CourseStore:
    """Courses and their video scripts (courses and video_scripts in video_service.db)."""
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
        # courses: one generation request for a document (request = what was asked, plan = the planner's
        #   modules, engine = "llm" or "template" planner). video_scripts: one row per planned video, with
        #   its video_json / audio_json scripts; module_index and video_index place it in the course.
        #   video_type is "regular" or "remedial" (shown after a failed test).
        """Create the tables (renaming them from their older names first if needed)."""
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS courses (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    policy_id INTEGER,
                    title TEXT,
                    status TEXT NOT NULL,
                    engine TEXT,
                    request TEXT NOT NULL DEFAULT '{}',
                    plan TEXT,
                    review TEXT,
                    warnings TEXT NOT NULL DEFAULT '[]',
                    error TEXT,
                    replans INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )""")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS video_scripts (
                    id TEXT PRIMARY KEY,
                    course_id TEXT NOT NULL,
                    module_index INTEGER NOT NULL,
                    video_index INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    video_type TEXT DEFAULT 'regular',
                    remedial_topic TEXT,
                    status TEXT NOT NULL,
                    plan_entry TEXT NOT NULL,
                    engine TEXT,
                    video_json TEXT,
                    audio_json TEXT,
                    review TEXT NOT NULL DEFAULT '[]',
                    notes TEXT NOT NULL DEFAULT '[]',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )""")
            try:
                conn.execute("ALTER TABLE video_scripts ADD COLUMN video_type TEXT DEFAULT 'regular'")
            except sqlite3.OperationalError:
                pass
            try:
                conn.execute("ALTER TABLE video_scripts ADD COLUMN remedial_topic TEXT")
            except sqlite3.OperationalError:
                pass
            conn.execute("CREATE INDEX IF NOT EXISTS idx_scripts_course ON video_scripts(course_id, module_index, video_index)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_courses_policy ON courses(policy_id, created_at)")

    @staticmethod
    def _row(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
        """Turn a row into a dict, parsing its JSON columns."""
        if row is None:
            return None
        d = dict(row)
        for key in JSON_FIELDS & d.keys():
            d[key] = json.loads(d[key]) if d[key] else None
        entry = d.get("plan_entry") or {}
        if "video_type" not in d or not d["video_type"]:
            d["video_type"] = entry.get("video_type", "regular")
        if "remedial_topic" not in d or not d["remedial_topic"]:
            d["remedial_topic"] = entry.get("remedial_topic")
        return d

    # courses
    #SAM
    def create_course(self, document_id: str, policy_id: Optional[int], title: Optional[str], request: Dict[str, Any]) -> Dict[str, Any]:
        """Create a queued course for a document and return it."""
        course_id = uuid.uuid4().hex[:12]
        with self._connect() as conn:
            conn.execute("INSERT INTO courses (id, document_id, policy_id, title, status, request, created_at, updated_at) "
                         "VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)",
                         (course_id, document_id, policy_id, title, json.dumps(request), _now(), _now()))
        return self.course(course_id)

    def course(self, course_id: str) -> Optional[Dict[str, Any]]:
        """Return a course by id, or None."""
        with self._connect() as conn:
            return self._row(conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone())

    def courses(self, policy_id: Optional[int] = None, document_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """List courses, newest first, optionally by policy or document."""
        sql, args = "SELECT * FROM courses WHERE 1=1", []
        if policy_id is not None:
            sql, args = sql + " AND policy_id = ?", args + [policy_id]
        if document_id:
            sql, args = sql + " AND document_id = ?", args + [document_id]
        with self._connect() as conn:
            return [self._row(r) for r in conn.execute(sql + " ORDER BY created_at DESC LIMIT ?", args + [limit])]

    def update_course(self, course_id: str, **fields: Any) -> None:
        """Change a course's fields."""
        if not fields:
            return
        values = [json.dumps(v) if k in JSON_FIELDS else v for k, v in fields.items()]
        with self._connect() as conn:
            conn.execute(f"UPDATE courses SET {', '.join(f'{k} = ?' for k in fields)}, updated_at = ? WHERE id = ?",
                         values + [_now(), course_id])

    def unfinished_courses(self) -> List[Dict[str, Any]]:
        """Courses still being planned, scripted or reviewed."""
        with self._connect() as conn:
            return [self._row(r) for r in conn.execute(
                "SELECT * FROM courses WHERE status IN ('queued', 'planning', 'scripting', 'reviewing')")]

    # video scripts
    def replace_videos(self, course_id: str, plan: Dict[str, Any], module_index: Optional[int] = None) -> None:
        """Create a pending row per planned video (all modules, or just one re-planned module)."""
        with self._connect() as conn:
            if module_index is None:
                conn.execute("DELETE FROM video_scripts WHERE course_id = ?", (course_id,))
            else:
                conn.execute("DELETE FROM video_scripts WHERE course_id = ? AND module_index = ?", (course_id, module_index))
            for module in plan["modules"]:
                if module_index is not None and module["index"] != module_index:
                    continue
                for video in module["videos"]:
                    vtype = (video.get("video_type") or "regular").lower()
                    vtype = "remedial" if "remedial" in vtype else "regular"
                    rtopic = video.get("remedial_topic")
                    entry = {**video, "module_index": module["index"], "module_title": module["title"],
                             "video_type": vtype, "remedial_topic": rtopic}
                    suffix = f"-{vtype}" if vtype == "remedial" else ""
                    vid = f"{course_id}-m{module['index']}-v{video['index']}{suffix}"
                    conn.execute("INSERT INTO video_scripts (id, course_id, module_index, video_index, title, "
                                 "video_type, remedial_topic, status, plan_entry, created_at, updated_at) "
                                 "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
                                 (vid, course_id, module["index"], video["index"], video["title"],
                                  vtype, rtopic, json.dumps(entry), _now(), _now()))

    def video(self, video_id: str) -> Optional[Dict[str, Any]]:
        """Return a video script by id, or None."""
        with self._connect() as conn:
            return self._row(conn.execute("SELECT * FROM video_scripts WHERE id = ?", (video_id,)).fetchone())

    def videos(self, course_id: str, video_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """A course's video scripts in course order, optionally of one type."""
        sql = "SELECT * FROM video_scripts WHERE course_id = ?"
        args = [course_id]
        if video_type:
            sql += " AND video_type = ?"
            args.append(video_type)
        sql += " ORDER BY module_index, video_index"
        with self._connect() as conn:
            return [self._row(r) for r in conn.execute(sql, args)]

    def update_video(self, video_id: str, **fields: Any) -> None:
        """Change a video script's fields."""
        values = [json.dumps(v) if k in JSON_FIELDS else v for k, v in fields.items()]
        with self._connect() as conn:
            conn.execute(f"UPDATE video_scripts SET {', '.join(f'{k} = ?' for k in fields)}, updated_at = ? WHERE id = ?",
                         values + [_now(), video_id])
