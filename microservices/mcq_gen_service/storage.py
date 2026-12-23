"""Normalized question bank (one row per question) replacing the JSON blobs in learning_assets.body.

Mirrors question_schema.questions in TO-Debug.md §4.3; SQLite for the prototype."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, Iterable, Iterator, List, Optional, Set, Tuple

from .config import settings
from .questions import fingerprint

COLUMNS = [
    "id", "legacy_qid", "document_id", "policy_id", "policy_title", "channel", "topic",
    "question_type", "prompt", "options", "answer", "correct_index", "rubric", "ideal_answer",
    "explanation", "difficulty", "marks", "status", "source", "source_chunk_id", "page_number",
    "citation_text", "fingerprint", "created_by", "created_at", "updated_at",
]
JSON_COLUMNS = ("options", "rubric")
EDITABLE = {"prompt", "options", "answer", "correct_index", "rubric", "ideal_answer", "explanation",
            "topic", "difficulty", "marks", "channel", "status"}


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    """Open a connection, commit when the block succeeds, and always close it."""
    conn = sqlite3.connect(str(settings.db_path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """questions: the question bank. question_type: MCQ, TrueFalse, FillBlank (a brochure sentence with its
    figure blanked out; the answer is the figure), Scenario (a customer situation, answered in sentences) or
    Short Answer. document_id is pdf-service's hex id; policy_id the monolith policy.
    source: "llm", "template" or "legacy" (imported; legacy_qid is its old id such as "52_0").
    source_chunk_id / page_number / citation_text: the brochure passage the question was written from.
    fingerprint: a hash of prompt + answer, used to skip duplicates. channel is one channel name or "All".
    FUTURE: rows are not deleted when their policy is; a policy-deleted event should remove them."""
    with _connect() as conn:
        found = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='questions'").fetchone()
        if found and "'FillBlank'" not in found[0]:
            # SQLite cannot widen a CHECK: rebuild the table with FillBlank allowed, rows and ids unchanged
            conn.execute("ALTER TABLE questions RENAME TO questions_before_fillblank")
            for column in ("document_id", "policy_id", "status", "channel", "topic", "fingerprint"):
                conn.execute(f"DROP INDEX IF EXISTS idx_questions_{column}")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS questions (
                id TEXT PRIMARY KEY,
                legacy_qid TEXT UNIQUE,
                document_id TEXT,
                policy_id INTEGER,
                policy_title TEXT,
                channel TEXT NOT NULL DEFAULT 'All',
                topic TEXT NOT NULL DEFAULT 'General',
                question_type TEXT NOT NULL CHECK (question_type IN ('MCQ', 'TrueFalse', 'FillBlank', 'Scenario', 'Short Answer')),
                prompt TEXT NOT NULL,
                options TEXT NOT NULL DEFAULT '[]',
                answer TEXT NOT NULL,
                correct_index INTEGER,
                rubric TEXT NOT NULL DEFAULT '[]',
                ideal_answer TEXT,
                explanation TEXT,
                difficulty TEXT NOT NULL DEFAULT 'Medium' CHECK (difficulty IN ('Easy', 'Medium', 'Hard')),
                marks INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'Needs Review' CHECK (status IN ('Needs Review', 'Approved', 'Rejected')),
                source TEXT NOT NULL,
                source_chunk_id TEXT,
                page_number INTEGER,
                citation_text TEXT,
                fingerprint TEXT NOT NULL,
                created_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        if found and "'FillBlank'" not in found[0]:
            conn.execute("INSERT INTO questions SELECT * FROM questions_before_fillblank")
            conn.execute("DROP TABLE questions_before_fillblank")
        for column in ("document_id", "policy_id", "status", "channel", "topic", "fingerprint"):
            conn.execute(f"CREATE INDEX IF NOT EXISTS idx_questions_{column} ON questions({column})")


init_db()


def _now() -> str:
    """Current UTC time as an ISO string ending in Z."""
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def _row(row: sqlite3.Row) -> Dict[str, Any]:
    """Turn a question row into a dict, parsing its JSON columns."""
    d = dict(row)
    for column in JSON_COLUMNS:
        d[column] = json.loads(d[column] or "[]")
    d.pop("fingerprint", None)
    return d


def _lookup_clause(ids: Iterable[str]) -> Tuple[str, List[str]]:
    """Questions are addressable by their UUID or by their old monolith qid ("52_0")."""
    ids = list(ids)
    marks = ",".join("?" for _ in ids)
    return f"(id IN ({marks}) OR legacy_qid IN ({marks}))", ids + ids


class QuestionStorage:
    """Reads and writes questions in mcq_service.db."""
    @staticmethod
    def insert_many(questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Save new questions, giving each an id and a duplicate fingerprint, and return them."""
        now = _now()
        rows = []
        for q in questions:
            row = {c: q.get(c) for c in COLUMNS}
            row["id"] = row["id"] or uuid.uuid4().hex
            row["fingerprint"] = fingerprint(q["prompt"], q["answer"])
            row["created_at"] = row["created_at"] or now
            row["updated_at"] = now
            for column in JSON_COLUMNS:
                row[column] = json.dumps(q.get(column) or [])
            rows.append(row)
        with _connect() as conn:
            conn.executemany(
                f"INSERT INTO questions ({','.join(COLUMNS)}) VALUES ({','.join('?' for _ in COLUMNS)})",
                [[r[c] for c in COLUMNS] for r in rows])
        return QuestionStorage.get_many([r["id"] for r in rows])

    @staticmethod
    def get(question_id: str) -> Optional[Dict[str, Any]]:
        """Return one question by id (or old question id), or None."""
        found = QuestionStorage.get_many([question_id])
        return found[0] if found else None

    @staticmethod
    def get_many(ids: List[str]) -> List[Dict[str, Any]]:
        """Return the questions with these ids (or old question ids), in the order asked."""
        if not ids:
            return []
        clause, params = _lookup_clause(ids)
        with _connect() as conn:
            rows = conn.execute(f"SELECT * FROM questions WHERE {clause}", params).fetchall()
        by_key = {}
        for r in rows:
            by_key[r["id"]] = r
            if r["legacy_qid"]:
                by_key[r["legacy_qid"]] = r
        # Keep the caller's order
        return [_row(by_key[i]) for i in dict.fromkeys(ids) if i in by_key]

    @staticmethod
    def list(filters: Dict[str, Any], limit: int = 50, offset: int = 0) -> Tuple[int, List[Dict[str, Any]]]:
        """Return the total and one page of questions matching the filters."""
        where, params = [], []
        for column in ("status", "channel", "document_id", "policy_id", "question_type", "difficulty", "topic", "source"):
            if filters.get(column) is not None:
                where.append(f"{column} = ?")
                params.append(filters[column])
        if filters.get("search"):
            where.append("LOWER(prompt) LIKE ?")
            params.append(f"%{filters['search'].lower()}%")
        sql_where = f"WHERE {' AND '.join(where)}" if where else ""
        with _connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM questions {sql_where}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM questions {sql_where} ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
                params + [limit, offset]).fetchall()
        return total, [_row(r) for r in rows]

    @staticmethod
    def update(question_id: str, changes: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Change a question's editable fields and return it, or None if not found."""
        current = QuestionStorage.get(question_id)
        if not current:
            return None
        changes = {k: v for k, v in changes.items() if k in EDITABLE}
        if not changes:
            return current
        merged = {**current, **changes}
        sets = {k: (json.dumps(v) if k in JSON_COLUMNS else v) for k, v in changes.items()}
        sets["fingerprint"] = fingerprint(merged["prompt"], merged["answer"])
        sets["updated_at"] = _now()
        with _connect() as conn:
            conn.execute(f"UPDATE questions SET {', '.join(f'{k} = ?' for k in sets)} WHERE id = ?",
                         list(sets.values()) + [current["id"]])
        return QuestionStorage.get(current["id"])

    @staticmethod
    def bulk_update(ids: List[str], status: Optional[str], channel: Optional[str]) -> int:
        """Set the status and/or channel of several questions; returns how many changed."""
        sets = {k: v for k, v in (("status", status), ("channel", channel)) if v is not None}
        sets["updated_at"] = _now()
        clause, params = _lookup_clause(ids)
        with _connect() as conn:
            cur = conn.execute(f"UPDATE questions SET {', '.join(f'{k} = ?' for k in sets)} WHERE {clause}",
                               list(sets.values()) + params)
            return cur.rowcount

    @staticmethod
    def delete_many(ids: List[str]) -> int:
        """Delete questions by id; returns how many were deleted."""
        clause, params = _lookup_clause(ids)
        with _connect() as conn:
            return conn.execute(f"DELETE FROM questions WHERE {clause}", params).rowcount

    @staticmethod
    def fingerprints_for_document(document_id: str) -> Set[str]:
        """The duplicate fingerprints of a document's questions."""
        with _connect() as conn:
            rows = conn.execute("SELECT fingerprint FROM questions WHERE document_id = ?", (document_id,)).fetchall()
        return {r[0] for r in rows}

    @staticmethod
    def existing_legacy_qids() -> Set[str]:
        """The old question ids already imported."""
        with _connect() as conn:
            rows = conn.execute("SELECT legacy_qid FROM questions WHERE legacy_qid IS NOT NULL").fetchall()
        return {r[0] for r in rows}

    @staticmethod
    def count() -> int:
        """The number of questions in the bank."""
        with _connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
