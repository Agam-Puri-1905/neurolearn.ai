"""Private pilot counts for the app owner: totals only, never names or anything a student wrote.

Only usernames listed in the ADMIN_USERNAMES setting can open it; everyone else gets "not found".
No third-party analytics, so nothing about the children leaves the server.
"""
import json
import os

from flask import Blueprint, abort, render_template, session

from db import get_db

bp = Blueprint("pilot_stats", __name__)


def _is_admin():
    allowed = {name.strip().lower() for name in os.getenv("ADMIN_USERNAMES", "").split(",") if name.strip()}
    if not allowed or not session.get("user_id"):
        return False
    row = get_db().execute("SELECT username FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    return bool(row) and row["username"].lower() in allowed


def pilot_counts(db):
    count = lambda sql, *args: db.execute(sql, args).fetchone()[0]  # noqa: E731
    roles = dict(db.execute("SELECT user_type, COUNT(*) FROM users GROUP BY user_type").fetchall())
    chapters_done = quizzes = score_total = 0
    for (progress_json,) in db.execute("SELECT chapter_progress_json FROM user_topics").fetchall():
        try:
            progress = json.loads(progress_json or "{}")
        except ValueError:
            continue
        for chapter in progress.values():
            # Untouched chapters are stored with a score of 0, so only finished chapters count.
            if not isinstance(chapter, dict) or not chapter.get("completed"):
                continue
            chapters_done += 1
            if isinstance(chapter.get("quiz_score"), (int, float)):
                quizzes += 1
                score_total += chapter["quiz_score"]
    return {
        "teachers": roles.get("teacher", 0),
        "parents": roles.get("parent", 0),
        "students": count("SELECT COUNT(*) FROM learners"),
        "students_approved": count("SELECT COUNT(*) FROM learners WHERE consent_status IN ('approved', 'not_needed')"),
        "students_waiting": count("SELECT COUNT(*) FROM learners WHERE consent_status = 'pending'"),
        "active_7_days": count("SELECT COUNT(DISTINCT learner_id) FROM user_topics "
                               "WHERE last_accessed >= datetime('now', '-7 days')"),
        "topics_uploaded": count("SELECT COUNT(*) FROM user_topics WHERE raw_content != ''"),
        "topics_cbse": count("SELECT COUNT(*) FROM user_topics WHERE raw_content = ''"),
        "chapters_done": chapters_done,
        "quizzes": quizzes,
        "average_score": round(score_total / quizzes) if quizzes else None,
        "webcam_allowed": count("SELECT COUNT(*) FROM learners WHERE camera_allowed = 1"),
        "reports_shared": count("SELECT COUNT(*) FROM reports"),
    }


@bp.route("/admin/pilot")
def pilot():
    if not _is_admin():
        abort(404)
    return render_template("pilot_stats.html", stats=pilot_counts(get_db()))
