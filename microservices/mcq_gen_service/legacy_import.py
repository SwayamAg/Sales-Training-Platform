"""One-way import of the monolith's question banks (JSON arrays in learning_assets.body).

Keeps each question's old qid ("52_0") as legacy_qid so existing assessments and the
frontend can still address it, skips the junk "Option A is correct" placeholders,
and is safe to re-run: questions already imported are left alone."""
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, Optional

from .questions import is_placeholder, normalize_question
from .storage import QuestionStorage

STATUS_MAP = {"approved": "Approved", "rejected": "Rejected"}
DIFFICULTIES = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}


def _question_type(q: Dict[str, Any]) -> str:
    """Work out an old question-bank question's type (TrueFalse, MCQ, Short Answer or Scenario)."""
    options = [str(o).strip().lower() for o in q.get("options") or []]
    if q.get("format") == "TrueFalse" or options == ["true", "false"]:
        return "TrueFalse"
    kind = str(q.get("question_type") or q.get("type") or "").strip()
    if kind.upper() == "MCQ":
        return "MCQ"
    return "Short Answer" if kind.lower() == "short answer" else "Scenario"


def _convert(q: Dict[str, Any], policy_id: Optional[int], policy_title: Optional[str]) -> Dict[str, Any]:
    """Turn an old question-bank question into this service's format."""
    qtype = _question_type(q)
    converted = normalize_question({
        "question_type": qtype,
        "prompt": q.get("prompt"),
        "options": q.get("options"),
        "answer": q.get("answer") or q.get("correct_answer"),
        "ideal_answer": q.get("ideal_answer"),
        "rubric": q.get("rubric"),
        "explanation": q.get("explanation"),
        "topic": q.get("topic"),
        "marks": q.get("marks"),
    })
    converted.update(
        legacy_qid=str(q["qid"]),
        policy_id=q.get("policy_id") or policy_id,
        policy_title=q.get("policy_title") or policy_title or "General",
        channel=q.get("channel") or "All",
        difficulty=DIFFICULTIES.get(str(q.get("difficulty") or "").lower(), "Medium"),
        status=STATUS_MAP.get(str(q.get("review_status") or "").lower(), "Needs Review"),
        source="legacy",
    )
    return converted


def import_legacy(db_path: Path, skip_placeholders: bool = True, dry_run: bool = False) -> Dict[str, Any]:
    """Copy the question banks out of the monolith's training.db (opened read-only).

    Placeholder questions can be skipped, and dry_run counts without saving.
    Returns counts of what was scanned, imported and skipped.
    """
    if not db_path.is_file():
        raise FileNotFoundError(f"Legacy database not found at {db_path}")
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)  # never write to the monolith DB
    try:
        rows = conn.execute("""
            SELECT la.id, la.policy_id, la.body, p.title
            FROM learning_assets la LEFT JOIN policies p ON p.id = la.policy_id
            WHERE la.asset_type = 'question_bank'
        """).fetchall()
    finally:
        conn.close()

    present = QuestionStorage.existing_legacy_qids()
    stats = {"scanned": 0, "imported": 0, "already_present": 0, "skipped_placeholders": 0, "invalid": 0}
    to_insert = []
    for asset_id, policy_id, body, policy_title in rows:
        try:
            questions = json.loads(body or "[]")
        except ValueError:
            questions = []
        for q in questions if isinstance(questions, list) else []:
            if not isinstance(q, dict):
                continue
            stats["scanned"] += 1
            if not q.get("qid"):
                stats["invalid"] += 1  # the monolith backfills qids on startup; unaddressable without one
                continue
            if str(q["qid"]) in present:
                stats["already_present"] += 1
                continue
            if skip_placeholders and is_placeholder(q):
                stats["skipped_placeholders"] += 1
                continue
            try:
                to_insert.append(_convert(q, policy_id, policy_title))
            except ValueError:
                stats["invalid"] += 1
                continue
            present.add(str(q["qid"]))

    if not dry_run and to_insert:
        QuestionStorage.insert_many(to_insert)
    stats["imported"] = len(to_insert)
    return {"source": str(db_path), "dry_run": dry_run, **stats}
