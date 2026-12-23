"""Report calculations over exported records (ported from backend/report_routes.py and the
monolith's phases / leaderboard). Pure functions: the inputs come from sources.py."""
from collections import defaultdict
from typing import Dict, List, Optional

DEFAULT_PASS = 70  # only for attempts whose test no longer exists


def _avg(values) -> float:
    """Average of the values that are not None, to one decimal place (0 if there are none)."""
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 1) if values else 0.0


def _pass_marks(tests: List[dict]) -> Dict[int, float]:
    """Each test's pass mark by test id."""
    return {t["id"]: (t.get("pass_percent") or DEFAULT_PASS) for t in tests}


def passed(attempt: dict, marks: Dict[int, float]) -> bool:
    """True when an attempt scored at least its test's pass mark."""
    return (attempt.get("score_percent") or 0) >= marks.get(attempt.get("assessment_id"), DEFAULT_PASS)


def executive(all_users: List[dict], tests: List[dict], attempts: List[dict], calls: List[dict]) -> dict:
    """Build the executive report: totals, per-channel and per-test results,
    and the questions failed most often, for active learners only.
    """
    learners = [u for u in all_users if u["role"] == "sales" and u["active"] == 1]
    learner_ids = {u["id"] for u in learners}
    marks = _pass_marks(tests)
    titles = {t["id"]: t for t in tests}
    # oldest first, so questions tied on fail rate keep a stable order (first seen first)
    attempts = sorted((a for a in attempts if a["user_id"] in learner_ids), key=lambda a: a["id"])
    calls = [c for c in calls if c["user_id"] in learner_ids]

    by_user = defaultdict(list)
    for att in attempts:
        by_user[att["user_id"]].append(att)

    channels = defaultdict(lambda: {"learners": 0, "attempted": 0, "passed": 0, "scores": [], "violations": 0})
    for u in learners:
        ch = channels[u["channel"] or "HSBC"]
        ch["learners"] += 1
        ch["violations"] += u["cheat_count"] or 0
        if by_user[u["id"]]:
            ch["attempted"] += 1
            ch["scores"].append(max(a["score_percent"] for a in by_user[u["id"]]))
            ch["passed"] += any(passed(a, marks) for a in by_user[u["id"]])
    channel_rows = [{
        "channel": name, "learners": c["learners"], "attempted": c["attempted"], "passed": c["passed"],
        "pass_rate": round(100 * c["passed"] / c["attempted"], 1) if c["attempted"] else 0.0,
        "avg_best_score": _avg(c["scores"]), "violations": c["violations"],
    } for name, c in sorted(channels.items())]

    # Question-level failure rates across every graded attempt (graded by assessment-engine)
    question_stats = defaultdict(lambda: {"attempts": 0, "wrong": 0, "prompt": "", "topic": "", "test": ""})
    topic_misses = defaultdict(int)
    for att in attempts:
        test = titles.get(att["assessment_id"])
        if not test:
            continue
        for row in att.get("questions") or []:
            stat = question_stats[(test["id"], row["prompt"])]
            stat.update(prompt=row["prompt"], topic=row["topic"], test=test["title"])
            stat["attempts"] += 1
            if not row["correct"]:
                stat["wrong"] += 1
                topic_misses[row["topic"]] += 1
    top_failed = sorted(
        ({**s, "fail_rate": round(100 * s["wrong"] / s["attempts"], 1)} for s in question_stats.values() if s["wrong"]),
        key=lambda s: (s["fail_rate"], s["attempts"]), reverse=True)[:10]

    test_rows = []
    for t in tests:
        mine = [x for x in attempts if x["assessment_id"] == t["id"]]
        if mine:
            test_rows.append({"id": t["id"], "title": t["title"], "channel": t["channel"], "attempts": len(mine),
                              "pass_rate": round(100 * sum(passed(x, marks) for x in mine) / len(mine), 1),
                              "avg_score": _avg(x["score_percent"] for x in mine)})

    attempted = [uid for uid in by_user if by_user[uid]]
    return {
        "totals": {
            "learners": len(learners), "attempted": len(attempted),
            "passed": sum(1 for uid in attempted if any(passed(a, marks) for a in by_user[uid])),
            "attempts": len(attempts), "avg_score": _avg(a["score_percent"] for a in attempts),
            "roleplay_calls": len(calls), "flagged_learners": sum(1 for u in learners if (u["cheat_count"] or 0) > 0),
        },
        "skills": {
            "product_knowledge": _avg(u["product_knowledge_score"] for u in learners if u["product_knowledge_score"]),
            "persuasion": _avg(u["persuasion_score"] for u in learners if u["persuasion_score"]),
            "empathy": _avg(u["empathy_score"] for u in learners if u["empathy_score"]),
        },
        "channels": channel_rows,
        "tests": sorted(test_rows, key=lambda t: t["pass_rate"]),
        "top_failed_questions": top_failed,
        "weak_topics": [{"topic": t, "misses": n} for t, n in sorted(topic_misses.items(), key=lambda x: -x[1])[:8]],
    }


def team_skills(all_users: List[dict], channel: Optional[str] = None, member_ids: Optional[set] = None) -> dict:
    """Skill averages of the active learners in a channel and/or a sales campaign (team); both filters
    apply together. A learner with no score yet for a skill does not pull that average down."""
    learners = [u for u in all_users if u["role"] == "sales" and u["active"] == 1
                and (not channel or (u["channel"] or "HSBC") == channel)
                and (member_ids is None or u["id"] in member_ids)]
    keys = {"product_knowledge": "product_knowledge_score", "persuasion": "persuasion_score", "empathy": "empathy_score"}
    return {"channel": channel, "learners": len(learners),
            "scored": sum(1 for u in learners if any(u[k] for k in keys.values())),
            "skills": {name: _avg(u[k] for u in learners if u[k]) for name, k in keys.items()}}


def executive_fallback(report: dict) -> str:
    """A Markdown summary of the executive report written from the numbers, for when the AI is unavailable."""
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


def learner(user: dict, tests: List[dict], attempts: List[dict], calls: List[dict], learning: dict) -> dict:
    """Build one learner's report: each test with its questions, topic accuracy, calls and videos."""
    marks = _pass_marks(tests)
    by_id = {t["id"]: t for t in tests}
    test_rows = []
    for att in attempts:
        test = by_id.get(att["assessment_id"])
        test_rows.append({
            "id": att["id"], "assessment_id": att["assessment_id"],
            "title": test["title"] if test else "Deleted test", "date": att["created_at"],
            "score_percent": att["score_percent"], "earned_marks": att["earned_marks"], "max_marks": att["max_marks"],
            "status": "Pass" if passed(att, marks) else "Fail",
            "proctor_warnings": att["proctor_warnings"] or 0, "duration_seconds": att["duration_seconds"],
            "duration_limit_minutes": test["duration_minutes"] if test else None,
            "questions": att.get("questions") or [],
        })
    call_rows = [{"id": c["id"], "date": c["created_at"], "score_percent": c["score_percent"],
                  "product_knowledge": c["product_knowledge_score"], "persuasion": c["persuasion_score"],
                  "empathy": c["empathy_score"], "verdict": c["customer_verdict"], "feedback": c["feedback"]}
                 for c in calls]

    topic_hits = defaultdict(lambda: [0, 0])
    for t in test_rows:
        for q in t["questions"]:
            topic_hits[q["topic"]][0] += q["correct"]
            topic_hits[q["topic"]][1] += 1
    topics = sorted(({"topic": k, "accuracy": round(100 * v[0] / v[1], 1), "questions": v[1]}
                     for k, v in topic_hits.items()), key=lambda x: x["accuracy"])

    playable = set(learning["playable_video_ids"])
    watched = len(playable & set(learning["watched_asset_ids"]))
    durations = [t["duration_seconds"] for t in test_rows if t["duration_seconds"]]
    return {
        "user": {k: user[k] for k in ("id", "name", "email", "channel", "branch", "enrollment_id", "active")},
        "metrics": {
            "product_knowledge": round(user["product_knowledge_score"] or 0, 1),
            "persuasion": round(user["persuasion_score"] or 0, 1),
            "empathy": round(user["empathy_score"] or 0, 1),
        },
        "summary": {
            "tests_taken": len(test_rows),
            "best_score": max((t["score_percent"] for t in test_rows), default=0),
            "avg_score": _avg(t["score_percent"] for t in test_rows),
            "passed": any(t["status"] == "Pass" for t in test_rows),
            "roleplay_calls": len(call_rows),
            "videos_watched": watched,
            "videos_total": len(playable),
        },
        "integrity": {
            "violations": user["cheat_count"] or 0,
            "warnings_in_tests": sum(t["proctor_warnings"] for t in test_rows),
            "tests_with_warnings": sum(1 for t in test_rows if t["proctor_warnings"]),
            "avg_duration_seconds": round(sum(durations) / len(durations)) if durations else None,
            "fastest_duration_seconds": min(durations) if durations else None,
        },
        "topics": topics,
        "tests": test_rows,
        "calls": call_rows,
    }


def coaching_fallback(report: dict, for_trainer: bool = True) -> str:
    """Rule-based coaching when the AI is offline: about the learner by name for a trainer, to "you" for the learner."""
    m, s = report["metrics"], report["summary"]
    name = report["user"]["name"].split()[0]
    # (trainer wording, learner wording)
    say = lambda trainer, learner: trainer if for_trainer else learner  # noqa: E731
    if not s["tests_taken"] and not s["roleplay_calls"]:
        return say(f"- {name} has not taken a test or practice call yet. Start with the assigned videos, then the first test.",
                   "- You have not taken a test or practice call yet. Start with the assigned videos, then your first test.")
    weakest = min(m, key=m.get)
    their = f"{name}'s" if for_trainer else "your"
    tips = [{
        "product_knowledge": f"- Product knowledge is {their} weakest area ({m['product_knowledge']}%). "
                             + say(f"{name} should re-watch the product modules and redo the question bank on missed topics.",
                                   "Re-watch the product modules and redo the question bank on the topics you missed."),
        "persuasion": f"- Persuasion is {their} weakest area ({m['persuasion']}%). "
                      + say(f"{name} should practise linking benefits to the customer's stated need and always propose a next step.",
                            "Practise linking benefits to the customer's stated need and always propose a next step."),
        "empathy": f"- Empathy is {their} weakest area ({m['empathy']}%). "
                   + say(f"{name} should acknowledge concerns before answering and ask about family and goals early in the call.",
                         "Acknowledge concerns before answering and ask about family and goals early in the call."),
    }[weakest]]
    weak_topics = [t["topic"] for t in report["topics"] if t["accuracy"] < 60][:3]
    if weak_topics:
        tips.append(f"- Topics to revise: {', '.join(weak_topics)}.")
    if not s["passed"] and s["tests_taken"]:
        tips.append(say(f"- {name}'s best score so far is {s['best_score']}%; schedule a reattempt after revising the topics above.",
                        f"- Your best score so far is {s['best_score']}%; reattempt the test after revising the topics above."))
    if s["roleplay_calls"] < 3:
        tips.append(say(f"- {name} should complete at least three live-call practice sessions to build confidence on objections.",
                        "- Complete at least three live-call practice sessions to build confidence on objections."))
    if report["integrity"]["violations"]:
        tips.append(say(f"- {report['integrity']['violations']} proctoring violation(s) recorded for {name}: discuss test conduct before the next attempt.",
                        f"- {report['integrity']['violations']} proctoring violation(s) were recorded on your tests: follow the test rules on your next attempt."))
    return "\n".join(tips)


def phases(learning: dict, tests: List[dict], attempts: List[dict]) -> dict:
    """The learner's three-phase journey: videos, then a passed test, then lead practice."""
    marks = _pass_marks(tests)
    playable = set(learning["playable_video_ids"])
    watched = len(playable & set(learning["watched_asset_ids"]))
    total = len(playable)
    # With no released videos there is nothing to watch: the step is not "done" (the dashboard showed every
    # learner as having watched the videos), but it must not hold back the tests either.
    no_videos = total == 0
    phase1_complete = not no_videos and watched >= total
    best = max((a["score_percent"] or 0 for a in attempts), default=0.0)
    has_passed = any(passed(a, marks) for a in attempts)
    progress = round((watched / max(1, total)) * 70 + (30 if has_passed else min(30, best * 0.3)), 1)
    return {
        "phase1": {"unlocked": True, "complete": phase1_complete, "watched": watched, "total": total,
                   "no_videos": no_videos},
        "phase2": {"unlocked": phase1_complete or no_videos, "complete": has_passed, "best_score": best},
        "phase3": {"unlocked": has_passed, "complete": False},
        "overall_progress": progress,
        "channel": learning["channel"],
    }


def leaderboard(all_users: List[dict], tests: List[dict], attempts: List[dict]) -> dict:
    """Ranked by best test score. 'passed' uses each test's own pass mark (the monolith assumed 70%)."""
    marks = _pass_marks(tests)
    rows = []
    for u in (u for u in all_users if u["role"] == "sales" and u["active"] == 1):
        mine = [a for a in attempts if a["user_id"] == u["id"]]
        rows.append({
            "user_id": u["id"], "name": u["name"], "channel": u["channel"], "branch": u["branch"],
            "attempts": len(mine),
            "best_score": max((a["score_percent"] or 0 for a in mine), default=0.0),
            "avg_score": round(sum(a["score_percent"] or 0 for a in mine) / len(mine), 1) if mine else 0.0,
            "passed": any(passed(a, marks) for a in mine),
        })
    rows.sort(key=lambda r: r["best_score"], reverse=True)
    return {"leaderboard": rows}


def find_user(all_users: List[dict], user_id: int) -> Optional[dict]:
    """Return the user with this id, or None."""
    return next((u for u in all_users if u["id"] == user_id), None)
