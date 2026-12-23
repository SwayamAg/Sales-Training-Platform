"""assessment-engine: test composition, assignment, papers, grading and proctoring.

Callers are identified by the gateway's X-User-ID / X-User-Role / X-User-Channel headers;
the service never takes a learner's identity from a request body."""
from contextlib import asynccontextmanager
import json
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..common import lead_matching, skills
from ..common.identity import Caller, admin, caller
from . import monolith
from .config import settings
from .feedback import written_answer_feedback
from .grading import (
    PASS_SHARE, breakdown, is_answer_wrong, is_for_user, is_objective, json_id_list, marks_of, normalize_question,
    objective_correct, paper_for_user, row_dict, score_answers, written_score,
    to_utc_naive, utc_iso,
)
from .models import Assessment, Attempt, ProctorEvent, get_db, init_db
from .schemas import (
    AssignRequest, BulkApprove, ComposeRequest, ProctorEventIn, QuestionReview, SubmitRequest, WindowUpdate,
)

VIOLATIONS = {"violation", "tab_switch", "window_blur", "fullscreen_exit", "paste_attempt", "copy_attempt"}

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Run startup when the app starts."""
    startup()
    yield


app = FastAPI(title="Sales Training Platform - Assessment Engine", version="1.0.0", lifespan=lifespan)


def startup() -> None:
    """Create the database (and copy the legacy tests on first start)."""
    init_db()


def _assessment(db: Session, assessment_id: int) -> Assessment:
    """Return a test by id (404 if not found)."""
    assessment = db.get(Assessment, assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return assessment


def _check_can_sit(assessment: Assessment, who: Caller, user_id: int) -> None:
    """Lock and window apply to everyone (as before); assignment applies to learners."""
    if not who.is_admin and not is_for_user(assessment, user_id, who.channel):
        raise HTTPException(status_code=403, detail="This test is not assigned to you")
    if assessment.is_locked:
        raise HTTPException(status_code=403, detail="This assessment is locked by your administrator")
    now = datetime.utcnow()
    if assessment.active_window_start and now < assessment.active_window_start:
        raise HTTPException(status_code=403, detail="Assessment not yet available")
    if assessment.active_window_end and now > assessment.active_window_end:
        raise HTTPException(status_code=403, detail="Assessment window has closed")


async def _assign(assessment: Assessment, channel: Optional[str], team_id: Optional[int], user_ids: List[int],
                  replace: bool = True) -> None:
    """Point a test at a whole channel, or at specific learners (channel 'Global')."""
    if channel and not (team_id or user_ids):
        assessment.channel = channel
        assessment.user_ids = None
        return
    ids = await monolith.resolve_learners(team_id=team_id, user_ids=user_ids)
    if not ids:
        raise HTTPException(status_code=400, detail="No active learners match this assignment")
    if not replace:
        ids = list(dict.fromkeys(json_id_list(assessment.user_ids) + ids))
    assessment.channel = "Global"
    assessment.user_ids = json.dumps(ids)


def _record(db: Session, user_id: int, assessment_id: Optional[int], event_type: str, details: dict = None) -> None:
    """Add a proctoring event to the session (the caller commits)."""
    db.add(ProctorEvent(user_id=user_id, assessment_id=assessment_id, event_type=event_type,
                        details=json.dumps(details or {})))


@app.get("/health")
def health(db: Session = Depends(get_db)):
    """Health check that also confirms the database can be read."""
    db.execute(text("SELECT 1 FROM assessments LIMIT 1"))
    return {"service": settings.service_name, "status": "healthy"}


# ── Composition & administration ─────────────────────────────────────────────
@app.post("/tests")
async def compose(payload: ComposeRequest, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Create a test from questions the gateway looked up (admins only).

    A dynamic test keeps a pool and gives each learner their own MCQ and scenario mix.
    """
    if not payload.qids:
        raise HTTPException(status_code=400, detail="Select at least one question")
    if len(payload.questions) != len(payload.qids):
        raise HTTPException(status_code=400, detail="Every qid needs its question (the gateway resolves them)")
    selected = [dict(q) for q in payload.questions]
    if payload.is_dynamic:
        total_marks = payload.mcq_count * 1 + payload.scenario_count * 2
        questions_json = json.dumps({"is_dynamic": True, "mcq_count": payload.mcq_count,
                                     "scenario_count": payload.scenario_count, "pool": selected}, indent=2)
    else:
        total_marks = sum(q.get("marks", 1) for q in selected)
        questions_json = json.dumps(selected, indent=2)

    assessment = Assessment(
        # the first question that belongs to a policy (general questions have none), for video recommendations
        policy_id=payload.policy_id or next((q["policy_id"] for q in selected if q.get("policy_id")), None),
        title=payload.title, test_type="test",
        test_number=1, phase=2, channel=payload.channel or "HSBC", max_marks=payload.max_marks or total_marks,
        pass_percent=payload.pass_percent, duration_minutes=payload.duration_minutes, questions_json=questions_json,
        path_position=1, is_locked=payload.is_locked, active_window_start=to_utc_naive(payload.active_window_start),
        active_window_end=to_utc_naive(payload.active_window_end), status="Approved", created_at=datetime.utcnow())
    explicit_users = list(payload.assigned_users or []) + list(payload.target_users or [])
    if payload.team_id or explicit_users:
        await _assign(assessment, None, payload.team_id, explicit_users)
    elif payload.channel and payload.channel not in ("Global", "All"):
        await _assign(assessment, payload.channel, None, [])
    else:
        assessment.channel = "All"
    db.add(assessment)
    db.commit()
    return row_dict(assessment)


@app.put("/assessments/{assessment_id}/window")
def update_window(assessment_id: int, payload: WindowUpdate, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Change a test's dates, length, title or pass mark (admins only)."""
    assessment = _assessment(db, assessment_id)
    if "active_window_start" in payload.model_fields_set:
        assessment.active_window_start = to_utc_naive(payload.active_window_start)
    if "active_window_end" in payload.model_fields_set:
        assessment.active_window_end = to_utc_naive(payload.active_window_end)
    if payload.duration_minutes is not None:
        assessment.duration_minutes = payload.duration_minutes
    if payload.channel is not None:
        assessment.channel = payload.channel
    if payload.status is not None:
        assessment.status = payload.status
    if payload.title:
        assessment.title = payload.title
    if payload.pass_percent is not None:
        assessment.pass_percent = max(1.0, min(100.0, payload.pass_percent))
    if payload.is_locked is not None:
        assessment.is_locked = 1 if payload.is_locked else 0
    db.commit()
    return row_dict(assessment)


@app.put("/assessments/{assessment_id}/assign")
async def assign(assessment_id: int, payload: AssignRequest, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Assign a test to a channel, team or learners (admins only)."""
    assessment = _assessment(db, assessment_id)
    if not (payload.channel or payload.team_id or payload.user_ids):
        raise HTTPException(status_code=400, detail="Choose a channel, team or learners")
    await _assign(assessment, payload.channel, payload.team_id, payload.user_ids, payload.replace)
    db.commit()
    return row_dict(assessment)


@app.post("/assessments/approve-bulk")
def approve_bulk(payload: BulkApprove, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Approve the listed tests, or all of them when no ids are given (admins only)."""
    query = db.query(Assessment)
    if payload.ids:
        query = query.filter(Assessment.id.in_(payload.ids))
    count = 0
    for assessment in query.all():
        assessment.status = "Approved"
        count += 1
    db.commit()
    return {"ok": True, "approved": count}


@app.post("/assessments/{assessment_id}/approve")
def approve(assessment_id: int, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Approve a test (admins only)."""
    _assessment(db, assessment_id).status = "Approved"
    db.commit()
    return {"ok": True}


@app.delete("/assessments/{assessment_id}")
def delete(assessment_id: int, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Delete a test (admins only)."""
    db.delete(_assessment(db, assessment_id))
    db.commit()
    return {"ok": True}


@app.post("/policies/{policy_id}/retire")
def retire_policy(policy_id: int, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """A policy was deleted: remove its tests and their test attempts.

    Only 'assessment' attempts: roleplay rows keep the lead id in assessment_id, and the
    monolith's old cascade deleted those too whenever the numbers collided (BUG-24)."""
    ids = [a.id for a in db.query(Assessment).filter(Assessment.policy_id == policy_id).all()]
    attempts = 0
    if ids:
        attempts = db.query(Attempt).filter(Attempt.assessment_id.in_(ids), Attempt.attempt_type == "assessment") \
            .delete(synchronize_session=False)
        db.query(Assessment).filter(Assessment.id.in_(ids)).delete(synchronize_session=False)
    db.commit()
    return {"ok": True, "tests_removed": len(ids), "attempts_removed": attempts}


@app.get("/questions")
def all_questions(who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Every question inside every test (admin review of test contents)."""
    out = []
    for assessment in db.query(Assessment).all():
        try:
            questions = json.loads(assessment.questions_json)
        except Exception:
            questions = []
        if isinstance(questions, dict):  # dynamic test: its pool
            questions = questions.get("pool", [])
        out.extend(normalize_question(q, i, assessment, for_learner=False) for i, q in enumerate(questions))
    return {"total": len(out), "questions": out}


@app.post("/questions/review")
def review_questions(payload: QuestionReview, who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Set the review status of questions inside tests (admins only)."""
    updated = 0
    for item in payload.items:
        assessment = db.get(Assessment, item.assessment_id)
        if not assessment:
            continue
        data = json.loads(assessment.questions_json or "[]")
        questions = data.get("pool", []) if isinstance(data, dict) else data
        if 0 <= item.question_index < len(questions):
            questions[item.question_index]["review_status"] = item.review_status
            updated += 1
            assessment.questions_json = json.dumps(data, indent=2)
    db.commit()
    return {"ok": True, "updated": updated}


# ── Sitting a test ───────────────────────────────────────────────────────────
@app.get("/assessments/{assessment_id}/paper")
def paper(assessment_id: int, user_id: int = 0, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """The learner's paper, without answers. Admins may preview anyone's paper with answers."""
    assessment = _assessment(db, assessment_id)
    target = user_id if who.is_admin else who.id
    if not who.is_admin:
        _check_can_sit(assessment, who, target)
        _record(db, target, assessment_id, "paper_issued")
        db.commit()
    questions = paper_for_user(assessment.questions_json, assessment.id, target)
    return {"assessment_id": assessment_id, "title": assessment.title, "question_count": len(questions),
            "questions": [normalize_question(q, i, assessment, for_learner=not who.is_admin) for i, q in enumerate(questions)]}


def _sitting(db: Session, user_id: int, assessment: Assessment):
    """When this sitting began (the first time the paper was issued since the learner's last submission
    of this test) and how many violations they had since, from the server's own record.

    BUG-29: this used to start at the latest issue, so re-opening the paper just before submitting
    reset the clock and dropped every earlier violation."""
    mine = (ProctorEvent.user_id == user_id, ProctorEvent.assessment_id == assessment.id)
    last_submit = (db.query(ProctorEvent).filter(*mine, ProctorEvent.event_type == "submitted")
                   .order_by(ProctorEvent.occurred_at.desc(), ProctorEvent.id.desc()).first())
    issued = db.query(ProctorEvent).filter(*mine, ProctorEvent.event_type == "paper_issued")
    if last_submit:
        issued = issued.filter(ProctorEvent.id > last_submit.id)
    first = issued.order_by(ProctorEvent.occurred_at.asc(), ProctorEvent.id.asc()).first()
    if not first:
        return None, 0
    violations = (db.query(ProctorEvent)
                  .filter(ProctorEvent.user_id == user_id, ProctorEvent.event_type.in_(VIOLATIONS),
                          ProctorEvent.occurred_at >= first.occurred_at,
                          (ProctorEvent.assessment_id == assessment.id) | (ProctorEvent.assessment_id.is_(None)))
                  .count())
    return first.occurred_at, violations


@app.post("/attempts")
async def submit(payload: SubmitRequest, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """Grade a learner's answers and save the attempt.

    Learners always submit as themselves. Overtime and proctoring flags come from the
    server's own records, not from what the browser reports.
    """
    user_id = (payload.user_id or who.id) if who.is_admin else who.id
    assessment = _assessment(db, payload.assessment_id)
    _check_can_sit(assessment, who, user_id)
    pass_mark = assessment.pass_percent or 70

    questions = paper_for_user(assessment.questions_json, assessment.id, user_id)
    percent, weak_all = score_answers(questions, payload.answers)
    earned = round((percent / 100) * assessment.max_marks, 2)
    strong_all = [q.get("topic") for q in questions if q.get("topic") and q.get("topic") not in weak_all]
    weak, strong = list(dict.fromkeys(weak_all))[:5], list(dict.fromkeys(strong_all))[:3]
    summary = {"score_percent": percent, "earned_marks": earned, "status": "Pass" if percent >= pass_mark else "Fail",
               "weak_topics": weak, "strong_topics": strong, "recommendations": [], "summary": "",
               "coaching_points": "", "empathy_score": None, "persuasion_score": None, "language_score": None}
    feedback, stored_feedback, empathy, persuasion = await written_answer_feedback(
        percent, assessment.policy_id, weak, strong, questions, payload.answers, summary)

    # Server-side record beats what the browser reports (SEC-07): the client cannot under-report
    # violations it already sent, and the time taken runs from when the paper was first issued.
    started, server_violations = _sitting(db, user_id, assessment)
    duration = int((datetime.utcnow() - started).total_seconds()) if started else payload.duration_seconds
    # What the server can see without the browser's help: answers sent for a paper this learner was
    # never given, and a sitting longer than the time limit (the countdown runs only in the browser)
    flags = []
    if not who.is_admin:
        limit = (assessment.duration_minutes or 0) * 60
        if not started:
            flags.append(("no_paper_issued", {}))
        elif limit and duration > limit + settings.overtime_grace_seconds:
            flags.append(("overtime", {"duration_seconds": duration, "limit_seconds": limit}))
    for flag, details in flags:
        _record(db, user_id, assessment.id, flag, details)
    attempt = Attempt(user_id=user_id, assessment_id=assessment.id, attempt_type="assessment", score_percent=percent,
                   product_knowledge_score=percent, empathy_score=empathy, persuasion_score=persuasion,
                   max_marks=assessment.max_marks, earned_marks=earned, answers_json=json.dumps(payload.answers),
                   ai_feedback=stored_feedback, proctor_warnings=max(payload.proctor_warnings, server_violations) + len(flags),
                   duration_seconds=duration, created_at=datetime.utcnow())
    db.add(attempt)
    if percent >= pass_mark:  # unlock the next test in the sequence
        following = db.query(Assessment).filter(Assessment.policy_id == assessment.policy_id,
                                                Assessment.path_position == (assessment.path_position or 0) + 1).first()
        if following and following.is_locked == 1:
            following.is_locked = 0
    _record(db, user_id, assessment.id, "submitted", {"score_percent": percent})
    db.commit()
    await skills.refresh(settings.analytics_url, user_id, who)
    await lead_matching.results_changed(settings.roleplay_url, "a graded assessment")

    wrong = [{"index": i, "prompt": q.get("prompt"), "expected": q.get("answer"),
              "answer": str(payload.answers.get(str(i), "") or "").strip(),
              "type": q.get("question_type") or q.get("type") or "Text"}
             for i, q in enumerate(questions) if is_answer_wrong(q, payload.answers.get(str(i), ""))]
    return {
        "attempt_id": attempt.id,
        "question_results": _question_results(questions, payload.answers),
        "score_percent": percent, "earned_marks": earned, "max_marks": assessment.max_marks, "pass_percent": pass_mark,
        "status": "Pass" if percent >= pass_mark else "Fail",
        "questions_attempted": len([a for a in payload.answers.values() if a]),
        "questions_correct": len(questions) - len(wrong), "wrong_questions": wrong,
        "weak_topics": weak, "strong_topics": strong,
        "video_recommendations": _recommend(await monolith.videos_for_policy(assessment.policy_id), weak),
        "ai_feedback": feedback if isinstance(feedback, dict) else {},
    }


def _question_results(questions: List[dict], answers: Dict[str, str]) -> List[dict]:
    """The submitted paper, question by question, for the learner's result screen: their answer, the
    brochure's answer and how it was marked. Only sent after the paper is handed in."""
    out = []
    for i, q in enumerate(questions):
        given = str(answers.get(str(i), "") or "").strip()
        marks = marks_of(q)
        if is_objective(q):
            share, note = (1.0 if objective_correct(q, given) else 0.0), ""
        else:
            share, note = written_score(q, given) if given else (0.0, "no answer")
        out.append({"index": i + 1, "prompt": q.get("prompt", ""), "type": q.get("question_type") or q.get("type") or "Scenario",
                    "options": q.get("options") or [], "selected_answer": given,
                    "correct_answer": q.get("answer") or q.get("ideal_answer") or "",
                    "is_correct": bool(given) and not is_answer_wrong(q, given),
                    "partly_correct": 0 < share < PASS_SHARE, "marks": marks, "earned_marks": round(share * marks, 2),
                    "topic": q.get("topic") or "", "explanation": q.get("explanation", ""), "grading_note": note})
    return out


def _recommend(videos: List[dict], topics: List[str]) -> List[dict]:
    """Pick videos to watch for the weak topics, remedial videos first."""
    picked = []

    def is_remedial(v: dict) -> bool:
        """True for remedial videos."""
        return (v.get("video_type") == "remedial" or
                "remedial" in (v.get("title") or "").lower() or
                bool(v.get("remedial_topic")))

    # Pass 1: Prioritize targeted remedial videos for each weak topic
    for topic in topics:
        token = topic.lower()
        for video in videos:
            if not is_remedial(video):
                continue
            v_topic = (video.get("remedial_topic") or "").lower()
            v_title = (video.get("title") or "").lower()
            v_chap = (video.get("chapter") or "").lower()
            if (token in v_title or token in v_chap or (v_topic and (token in v_topic or v_topic in token))) \
                    and not any(p["id"] == video["id"] for p in picked):
                picked.append({**video, "recommended_reason": f"Remedial focus for weak topic: {topic}"})
                break

    # Pass 2: Fall back to regular videos for any remaining weak topics
    for topic in topics:
        token = topic.lower()
        for video in videos:
            v_title = (video.get("title") or "").lower()
            v_chap = (video.get("chapter") or "").lower()
            if (token in v_title or token in v_chap) and not any(p["id"] == video["id"] for p in picked):
                picked.append({**video, "recommended_reason": f"Topic review: {topic}"})
                break

    # Pass 3: Fill up to 3 with remaining remedial videos, then general videos
    if len(picked) < 3:
        for video in videos:
            if is_remedial(video) and not any(p["id"] == video["id"] for p in picked):
                picked.append({**video, "recommended_reason": "Recommended remedial revision"})
                if len(picked) >= 3:
                    break

    if len(picked) < 3:
        for video in videos:
            if not any(p["id"] == video["id"] for p in picked):
                picked.append(video)
                if len(picked) >= 3:
                    break

    return picked[:3]


# ── Exports for analytics-service ────────────────────────────────────────────
@app.get("/export/assessments")
def export_assessments(who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """Test settings (no questions) for reports."""
    return [{"id": a.id, "title": a.title, "channel": a.channel, "policy_id": a.policy_id, "pass_percent": a.pass_percent,
             "duration_minutes": a.duration_minutes, "status": a.status} for a in db.query(Assessment).all()]


def _questions_of(assessment: Assessment) -> list:
    """Return a test's questions (the pool, for dynamic tests)."""
    try:
        data = json.loads(assessment.questions_json or "[]")
    except ValueError:
        return []
    return data.get("pool", []) if isinstance(data, dict) else data if isinstance(data, list) else []


@app.get("/export/tests")
def export_tests(who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """Tests as the bootstrap lists them: every column except the questions, plus question_count and the
    policies their questions come from. (The monolith's version crashed on dynamic tests: BUG-27.)"""
    rows = []
    for a in db.query(Assessment).all():
        data = row_dict(a)
        data.pop("questions_json", None)
        try:
            spec = json.loads(a.questions_json or "[]")
        except ValueError:
            spec = []
        dynamic = isinstance(spec, dict)
        data["question_count"] = (spec.get("mcq_count", 0) + spec.get("scenario_count", 0)) if dynamic else len(_questions_of(a))
        data["question_policy_ids"] = sorted({q["policy_id"] for q in _questions_of(a) if isinstance(q, dict) and q.get("policy_id")})
        rows.append(data)
    return rows


@app.get("/export/attempt-rows")
def export_attempt_rows(who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """Test attempts as full rows, newest first (merged into the bootstrap's 'attempts'). Learners: their own."""
    query = db.query(Attempt)
    if not who.is_admin:
        query = query.filter(Attempt.user_id == who.id)
    return [row_dict(a) for a in query.order_by(Attempt.id.desc()).all()]


@app.get("/export/scores")
def export_scores(who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """Everyone's test scores and nothing else: what the leaderboard shows every learner."""
    return [{"user_id": a.user_id, "assessment_id": a.assessment_id, "score_percent": a.score_percent}
            for a in db.query(Attempt).filter(Attempt.attempt_type == "assessment").all()]


@app.get("/attempts/{attempt_id}/mistakes")
def attempt_mistakes(attempt_id: int, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """What the learner got wrong or only partly right in one attempt, with the brochure passage each
    question was written from: the input to their personal remedial lesson. Only their own, or an admin."""
    att = db.query(Attempt).filter(Attempt.id == attempt_id, Attempt.attempt_type == "assessment").first()
    if not att or (not who.is_admin and att.user_id != who.id):
        raise HTTPException(status_code=404, detail="Attempt not found")
    test = db.query(Assessment).filter(Assessment.id == att.assessment_id).first()
    if not test:
        raise HTTPException(status_code=404, detail="The test for this attempt no longer exists")
    try:
        answers = json.loads(att.answers_json or "{}")
    except ValueError:
        answers = {}
    questions = paper_for_user(test.questions_json, test.id, att.user_id)
    mistakes = []
    for result, q in zip(_question_results(questions, answers if isinstance(answers, dict) else {}), questions):
        if result["is_correct"]:
            continue
        figures = [t for t in (q.get("rubric") or []) if any(ch.isdigit() for ch in str(t))]
        mistakes.append({**{k: result[k] for k in ("index", "prompt", "type", "options", "selected_answer", "correct_answer",
                                                   "partly_correct", "marks", "earned_marks", "topic", "explanation",
                                                   "grading_note")},
                         "format": q.get("format") or "", "figure": figures[0] if figures else "",
                         "brochure_sentence": q.get("citation_text") or "", "page_number": q.get("page_number")})
    return {"attempt_id": att.id, "user_id": att.user_id, "assessment_id": test.id, "assessment_title": test.title,
            "policy_id": test.policy_id, "score_percent": att.score_percent,
            "passed": (att.score_percent or 0) >= (test.pass_percent or 70), "mistakes": mistakes}


@app.get("/export/attempts")
def export_attempts(user_id: Optional[int] = None, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """Test attempts, graded question by question for admins. Learners get only their own, without answer keys."""
    if not who.is_admin:
        user_id = who.id
    query = db.query(Attempt).filter(Attempt.attempt_type == "assessment")
    if user_id is not None:
        query = query.filter(Attempt.user_id == user_id)
    tests = {a.id: a for a in db.query(Assessment).all()}
    rows = []
    for att in query.order_by(Attempt.id.desc()).all():
        row = {c: getattr(att, c) for c in ("id", "user_id", "assessment_id", "score_percent", "earned_marks", "max_marks",
                                            "proctor_warnings", "duration_seconds", "product_knowledge_score",
                                            "empathy_score", "persuasion_score")}
        row["created_at"] = utc_iso(att.created_at)
        test = tests.get(att.assessment_id)
        row["pass_percent"] = (test.pass_percent if test else None) or 70
        row["passed"] = (att.score_percent or 0) >= row["pass_percent"]
        if who.is_admin and test:
            try:
                answers = json.loads(att.answers_json or "{}")
            except ValueError:
                answers = {}
            row["questions"] = breakdown(test.questions_json, test.id, att.user_id, answers if isinstance(answers, dict) else {})
        rows.append(row)
    return rows


# ── Proctoring ───────────────────────────────────────────────────────────────
@app.post("/proctor/events")
async def proctor_event(payload: ProctorEventIn, who: Caller = Depends(caller), db: Session = Depends(get_db)):
    """Record a proctoring event for the caller; violations also raise their cheat count."""
    _record(db, who.id, payload.assessment_id, payload.event_type, payload.details)
    db.commit()
    cheat_count = await monolith.count_violation(who.id) if payload.event_type in VIOLATIONS else None
    return {"ok": True, "cheat_count": cheat_count}


@app.get("/proctor/events")
def proctor_log(user_id: Optional[int] = None, assessment_id: Optional[int] = None,
                limit: int = Query(200, ge=1, le=2000), who: Caller = Depends(admin), db: Session = Depends(get_db)):
    """Audit trail for the learner deep dive: papers issued, violations, submissions."""
    query = db.query(ProctorEvent)
    if user_id is not None:
        query = query.filter(ProctorEvent.user_id == user_id)
    if assessment_id is not None:
        query = query.filter(ProctorEvent.assessment_id == assessment_id)
    rows = query.order_by(ProctorEvent.occurred_at.desc(), ProctorEvent.id.desc()).limit(limit).all()
    return [{"id": e.id, "user_id": e.user_id, "assessment_id": e.assessment_id, "event_type": e.event_type,
             "details": json.loads(e.details or "{}"), "occurred_at": utc_iso(e.occurred_at)} for e in rows]
