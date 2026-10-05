"""Executive and individual-learner reports (admin only)."""
import json
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .ai import ai_service
from .database import get_db
from .models import Assessment, Attempt, LearningAsset, Policy, User, UserProgress
from .services import assessment_questions_for_user, is_answer_wrong, is_mcq, utc_iso, video_file_missing

router = APIRouter()


def _avg(values) -> float:
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 1) if values else 0.0


def _answers(attempt: Attempt) -> dict:
    try:
        data = json.loads(attempt.answers_json or "{}")
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _feedback(attempt: Attempt) -> dict:
    try:
        data = json.loads(attempt.ai_feedback or "{}")
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _question_breakdown(assessment: Assessment, attempt: Attempt) -> list[dict]:
    answers = _answers(attempt)
    rows = []
    for idx, q in enumerate(assessment_questions_for_user(assessment, attempt.user_id)):
        given = str(answers.get(str(idx), "") or "").strip()
        rows.append({
            "index": idx,
            "prompt": q.get("prompt", ""),
            "type": "MCQ" if is_mcq(q) else (q.get("question_type") or q.get("type") or "Scenario"),
            "topic": q.get("topic") or "General",
            "answer_given": given,
            "correct_answer": q.get("answer") or q.get("ideal_answer") or "",
            "explanation": q.get("explanation", ""),
            "correct": bool(given) and not is_answer_wrong(q, given),
        })
    return rows


@router.get("/api/reports/executive")
def executive_report(db: Session = Depends(get_db)) -> dict:
    learners = db.query(User).filter(User.role == "sales", User.active == 1).all()
    learner_ids = {u.id for u in learners}
    assessments = {a.id: a for a in db.query(Assessment).all()}
    attempts = [a for a in db.query(Attempt).filter(Attempt.attempt_type == "assessment").all()
                if a.user_id in learner_ids]
    roleplays = [a for a in db.query(Attempt).filter(Attempt.attempt_type == "lead_roleplay").all()
                 if a.user_id in learner_ids]

    def passed(attempt: Attempt) -> bool:
        a = assessments.get(attempt.assessment_id)
        return attempt.score_percent >= ((a.pass_percent if a else None) or 70)

    by_user = defaultdict(list)
    for att in attempts:
        by_user[att.user_id].append(att)

    channels = defaultdict(lambda: {"learners": 0, "attempted": 0, "passed": 0, "scores": [], "violations": 0})
    for u in learners:
        ch = channels[u.channel or "HSBC"]
        ch["learners"] += 1
        ch["violations"] += u.cheat_count or 0
        if by_user[u.id]:
            ch["attempted"] += 1
            ch["scores"].append(max(a.score_percent for a in by_user[u.id]))
            ch["passed"] += any(passed(a) for a in by_user[u.id])
    channel_rows = [{
        "channel": name,
        "learners": c["learners"],
        "attempted": c["attempted"],
        "passed": c["passed"],
        "pass_rate": round(100 * c["passed"] / c["attempted"], 1) if c["attempted"] else 0.0,
        "avg_best_score": _avg(c["scores"]),
        "violations": c["violations"],
    } for name, c in sorted(channels.items())]

    # Question-level failure rates across every graded attempt
    question_stats = defaultdict(lambda: {"attempts": 0, "wrong": 0, "prompt": "", "topic": "", "test": ""})
    topic_misses = defaultdict(int)
    for att in attempts:
        assessment = assessments.get(att.assessment_id)
        if not assessment:
            continue
        for row in _question_breakdown(assessment, att):
            key = (assessment.id, row["prompt"])
            stat = question_stats[key]
            stat.update(prompt=row["prompt"], topic=row["topic"], test=assessment.title)
            stat["attempts"] += 1
            if not row["correct"]:
                stat["wrong"] += 1
                topic_misses[row["topic"]] += 1
    top_failed = sorted(
        ({**s, "fail_rate": round(100 * s["wrong"] / s["attempts"], 1)} for s in question_stats.values() if s["wrong"]),
        key=lambda s: (s["fail_rate"], s["attempts"]), reverse=True)[:10]

    test_rows = []
    for a in assessments.values():
        test_attempts = [x for x in attempts if x.assessment_id == a.id]
        if test_attempts:
            test_rows.append({"id": a.id, "title": a.title, "channel": a.channel, "attempts": len(test_attempts),
                              "pass_rate": round(100 * sum(passed(x) for x in test_attempts) / len(test_attempts), 1),
                              "avg_score": _avg(x.score_percent for x in test_attempts)})

    attempted_users = [uid for uid in by_user if by_user[uid]]
    return {
        "totals": {
            "learners": len(learners),
            "attempted": len(attempted_users),
            "passed": sum(1 for uid in attempted_users if any(passed(a) for a in by_user[uid])),
            "attempts": len(attempts),
            "avg_score": _avg(a.score_percent for a in attempts),
            "roleplay_calls": len(roleplays),
            "flagged_learners": sum(1 for u in learners if (u.cheat_count or 0) > 0),
        },
        "skills": {
            "product_knowledge": _avg(u.product_knowledge_score for u in learners if u.product_knowledge_score),
            "persuasion": _avg(u.persuasion_score for u in learners if u.persuasion_score),
            "empathy": _avg(u.empathy_score for u in learners if u.empathy_score),
        },
        "channels": channel_rows,
        "tests": sorted(test_rows, key=lambda t: t["pass_rate"]),
        "top_failed_questions": top_failed,
        "weak_topics": [{"topic": t, "misses": n} for t, n in sorted(topic_misses.items(), key=lambda x: -x[1])[:8]],
    }


def _executive_fallback(report: dict) -> str:
    t = report["totals"]
    lines = [f"- {t['attempted']} of {t['learners']} active learners have taken a test; "
             f"{t['passed']} have passed at least one (average score {t['avg_score']}%)."]
    graded = [c for c in report["channels"] if c["attempted"]]
    if len(graded) > 1:
        best = max(graded, key=lambda c: c["pass_rate"])
        worst = min(graded, key=lambda c: c["pass_rate"])
        lines.append(f"- {best['channel']} leads with a {best['pass_rate']}% pass rate; "
                     f"{worst['channel']} trails at {worst['pass_rate']}%.")
    not_started = [c["channel"] for c in report["channels"] if c["learners"] and not c["attempted"]]
    if not_started:
        lines.append(f"- No test attempts yet from: {', '.join(not_started)}.")
    if report["weak_topics"]:
        lines.append("- Most-missed topics: " + ", ".join(w["topic"] for w in report["weak_topics"][:4]) + ".")
    if report["top_failed_questions"]:
        q = report["top_failed_questions"][0]
        lines.append(f"- Hardest question ({q['fail_rate']}% wrong): \"{q['prompt'][:140]}\"")
    skills = report["skills"]
    if any(skills.values()):
        weakest = min(skills, key=lambda k: skills[k] or 101)
        lines.append(f"- Weakest skill across the team: {weakest.replace('_', ' ')} ({skills[weakest]}%).")
    if t["flagged_learners"]:
        lines.append(f"- {t['flagged_learners']} learner(s) have proctoring violations to review.")
    return "\n".join(lines)


@router.post("/api/reports/executive/ai-summary")
async def executive_ai_summary(db: Session = Depends(get_db)) -> dict:
    report = executive_report(db)
    summary = await ai_service.try_complete(
        "You are the head of sales training at an Indian life insurer, writing for senior management. Be concise and specific.",
        "Write a short executive summary (5-7 markdown bullet points) of this training data: overall readiness, "
        "channel comparison, the biggest knowledge gaps, and 2 concrete actions for the training team. "
        "Only use the numbers given.\n\n" + json.dumps(report, default=str)[:12000],
    )
    if summary:
        return {"summary": summary, "source": "ai"}
    return {"summary": _executive_fallback(report), "source": "offline"}


@router.get("/api/reports/learner/{user_id}")
def learner_report(user_id: int, db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    assessments = {a.id: a for a in db.query(Assessment).all()}
    attempts = db.query(Attempt).filter(Attempt.user_id == user_id).order_by(Attempt.id.desc()).all()

    tests = []
    for att in (a for a in attempts if a.attempt_type == "assessment"):
        assessment = assessments.get(att.assessment_id)
        breakdown = _question_breakdown(assessment, att) if assessment else []
        pass_mark = (assessment.pass_percent if assessment else None) or 70
        tests.append({
            "id": att.id,
            "assessment_id": att.assessment_id,
            "title": assessment.title if assessment else "Deleted test",
            "date": utc_iso(att.created_at),
            "score_percent": att.score_percent,
            "earned_marks": att.earned_marks,
            "max_marks": att.max_marks,
            "status": "Pass" if att.score_percent >= pass_mark else "Fail",
            "proctor_warnings": att.proctor_warnings or 0,
            "duration_seconds": att.duration_seconds,
            "duration_limit_minutes": assessment.duration_minutes if assessment else None,
            "questions": breakdown,
        })

    calls = []
    for att in (a for a in attempts if a.attempt_type == "lead_roleplay"):
        fb = _feedback(att)
        calls.append({
            "id": att.id, "date": utc_iso(att.created_at), "score_percent": att.score_percent,
            "product_knowledge": att.product_knowledge_score, "persuasion": att.persuasion_score,
            "empathy": att.empathy_score, "verdict": fb.get("customer_verdict", "—"),
            "feedback": fb.get("feedback", ""),
        })

    topic_hits = defaultdict(lambda: [0, 0])
    for t in tests:
        for q in t["questions"]:
            topic_hits[q["topic"]][0] += q["correct"]
            topic_hits[q["topic"]][1] += 1
    topics = sorted(({"topic": k, "accuracy": round(100 * v[0] / v[1], 1), "questions": v[1]}
                     for k, v in topic_hits.items()), key=lambda x: x["accuracy"])

    channel_policy_ids = [p.id for p in db.query(Policy).all()
                          if (user.channel or "HSBC") in [c.strip() for c in (p.channel or "HSBC").split(",")]]
    playable = [a.id for a in db.query(LearningAsset).filter(
        LearningAsset.asset_type == "video_package", LearningAsset.status == "Approved",
        LearningAsset.policy_id.in_(channel_policy_ids)).all() if not video_file_missing(a)] if channel_policy_ids else []
    videos = len(playable)
    watched = db.query(UserProgress).filter(UserProgress.user_id == user_id, UserProgress.progress_type == "video_watched",
                                            UserProgress.asset_id.in_(playable)).count() if playable else 0
    durations = [t["duration_seconds"] for t in tests if t["duration_seconds"]]
    return {
        "user": {"id": user.id, "name": user.name, "email": user.email, "channel": user.channel,
                 "branch": user.branch, "enrollment_id": user.enrollment_id, "active": user.active},
        "metrics": {
            "product_knowledge": round(user.product_knowledge_score or 0, 1),
            "persuasion": round(user.persuasion_score or 0, 1),
            "empathy": round(user.empathy_score or 0, 1),
        },
        "summary": {
            "tests_taken": len(tests),
            "best_score": max((t["score_percent"] for t in tests), default=0),
            "avg_score": _avg(t["score_percent"] for t in tests),
            "passed": any(t["status"] == "Pass" for t in tests),
            "roleplay_calls": len(calls),
            "videos_watched": min(watched, videos) if videos else watched,
            "videos_total": videos,
        },
        "integrity": {
            "violations": user.cheat_count or 0,
            "warnings_in_tests": sum(t["proctor_warnings"] for t in tests),
            "tests_with_warnings": sum(1 for t in tests if t["proctor_warnings"]),
            "avg_duration_seconds": round(sum(durations) / len(durations)) if durations else None,
            "fastest_duration_seconds": min(durations) if durations else None,
        },
        "topics": topics,
        "tests": tests,
        "calls": calls,
    }


def _coaching_fallback(report: dict) -> str:
    m, s = report["metrics"], report["summary"]
    name = report["user"]["name"].split()[0]
    if not s["tests_taken"] and not s["roleplay_calls"]:
        return f"- {name} has not taken a test or practice call yet. Start with the assigned videos, then the first test."
    tips = []
    weakest = min(m, key=m.get)
    tips.append({
        "product_knowledge": f"- Product knowledge is the weakest area ({m['product_knowledge']}%). Re-watch the product modules and redo the question bank on missed topics.",
        "persuasion": f"- Persuasion is the weakest area ({m['persuasion']}%). Practise linking benefits to the customer's stated need and always propose a next step.",
        "empathy": f"- Empathy is the weakest area ({m['empathy']}%). Acknowledge concerns before answering and ask about family and goals early in the call.",
    }[weakest])
    weak_topics = [t["topic"] for t in report["topics"] if t["accuracy"] < 60][:3]
    if weak_topics:
        tips.append(f"- Topics to revise: {', '.join(weak_topics)}.")
    if not s["passed"] and s["tests_taken"]:
        tips.append(f"- Best score so far is {s['best_score']}%; schedule a reattempt after revising the topics above.")
    if s["roleplay_calls"] < 3:
        tips.append("- Complete at least three live-call practice sessions to build confidence on objections.")
    if report["integrity"]["violations"]:
        tips.append(f"- {report['integrity']['violations']} proctoring violation(s) recorded — discuss test conduct before the next attempt.")
    return "\n".join(tips)


@router.post("/api/reports/learner/{user_id}/coaching")
async def learner_coaching(user_id: int, db: Session = Depends(get_db)) -> dict:
    report = learner_report(user_id, db)
    compact = {k: report[k] for k in ("metrics", "summary", "integrity", "topics")}
    compact["recent_tests"] = [{k: t[k] for k in ("title", "score_percent", "status")} for t in report["tests"][:5]]
    compact["recent_calls"] = [{k: c[k] for k in ("score_percent", "verdict", "feedback")} for c in report["calls"][:3]]
    advice = await ai_service.try_complete(
        "You are a supportive but direct sales coach at an Indian life insurer.",
        f"Write personalised coaching for {report['user']['name']} as 4-6 markdown bullet points: what they do well, "
        "the specific gaps (cite topics and scores), and concrete practice steps for the next two weeks. "
        "Use only the data given.\n\n" + json.dumps(compact, default=str)[:10000],
    )
    if advice:
        return {"advice": advice, "source": "ai"}
    return {"advice": _coaching_fallback(report), "source": "offline"}
