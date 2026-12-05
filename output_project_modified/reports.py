"""Progress reports.

Teachers and parents see each student's progress. A teacher can send the parent a
snapshot by email: a private link that works without an account.
"""
import json

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from accounts import CAN_LEARN, guardian_required, own_learner
from db import get_db
from utils.mailer import EmailNotSent, send_email

bp = Blueprint("reports", __name__)

SHARED_LINK_MAX_AGE = 30 * 24 * 3600
VIEW_EVENTS = ("switched_story", "switched_simple", "went_back")


def _serializer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="shared-report")


def _average(numbers):
    return round(sum(numbers) / len(numbers)) if numbers else None


def build_report(learner_id):
    """Progress per topic, overall quiz average and webcam mood mix for one student."""
    db = get_db()
    topics, all_scores = [], []
    rows = db.execute("SELECT * FROM user_topics WHERE learner_id = ? ORDER BY last_accessed DESC", (learner_id,))
    for row in rows:
        chapters = json.loads(row["syllabus_json"] or "{}").get("chapters", [])
        progress = json.loads(row["chapter_progress_json"] or "{}").values()
        done = [p for p in progress if isinstance(p, dict) and p.get("completed")]
        scores = [p["quiz_score"] for p in done if isinstance(p.get("quiz_score"), (int, float))]
        all_scores += scores
        topics.append({
            "title": row["topic_title"] or "Untitled topic",
            "chapters_done": len(done),
            "chapters_total": len(chapters),
            "average_quiz": _average(scores),
            "last_active": (row["last_accessed"] or "")[:10],
        })

    counts = db.execute(
        "SELECT emotion_state, COUNT(*) AS n FROM emotion_logs WHERE learner_id = ? "
        "GROUP BY emotion_state ORDER BY n DESC, emotion_state", (learner_id,)).fetchall()
    events = {c["emotion_state"]: c["n"] for c in counts if c["emotion_state"] in VIEW_EVENTS}
    moods = [c for c in counts if c["emotion_state"] not in VIEW_EVENTS]
    readings = sum(m["n"] for m in moods)
    return {
        "topics": topics,
        "chapters_done": sum(t["chapters_done"] for t in topics),
        "average_quiz": _average(all_scores),
        "moods": [{"state": m["emotion_state"], "percent": round(m["n"] * 100 / readings)} for m in moods],
        # How often the webcam changed the lesson view, and how often the student chose to go back.
        "view_changes": events.get("switched_story", 0) + events.get("switched_simple", 0),
        "went_back": events.get("went_back", 0),
    }


@bp.route("/students/<int:learner_id>/report", methods=["GET", "POST"])
@guardian_required
def student_report(learner_id):
    learner = own_learner(learner_id)
    if not learner:
        abort(404)
    can_share = bool(learner["parent_email"]) and learner["consent_status"] in CAN_LEARN

    if request.method == "POST":
        if not can_share:
            abort(400)
        db = get_db()
        report_id = db.execute(
            "INSERT INTO reports (learner_id, shared_by, sent_to, note, data_json) VALUES (?, ?, ?, ?, ?)",
            (learner_id, session["user_id"], learner["parent_email"],
             request.form.get("note", "").strip()[:1000] or None, json.dumps(build_report(learner_id))),
        ).lastrowid
        db.commit()
        sharer = session.get("display_name")
        link = url_for("reports.shared_report", token=_serializer().dumps(report_id), _external=True)
        body = (
            f"Hello,\n\n{sharer} has shared a learning report for {learner['name']} on NeuroLearn.\n\n"
            f"View it here (the link works for 30 days):\n{link}\n\n"
            "This report is private to you. Please don't forward the link.\n"
        )
        try:
            send_email(learner["parent_email"], f"{learner['name']}'s learning report from {sharer}", body)
            flash(f"Report sent to {learner['name']}'s parent.")
        except EmailNotSent as error:
            current_app.logger.warning("Report %s not sent: %s", report_id, error)
            db.execute("DELETE FROM reports WHERE id = ?", (report_id,))
            db.commit()
            flash("We couldn't send the report email. Please try again later.")
        return redirect(url_for("reports.student_report", learner_id=learner_id))

    return render_template("report.html", learner_name=learner["name"], report=build_report(learner_id),
                           learner=learner, can_share=can_share, shared=None)


@bp.route("/reports/<token>")
def shared_report(token):
    try:
        report_id = _serializer().loads(token, max_age=SHARED_LINK_MAX_AGE)
    except SignatureExpired:
        return render_template("report.html", problem="expired"), 410
    except BadSignature:
        abort(404)
    shared = get_db().execute(
        "SELECT reports.*, learners.name AS learner_name, users.display_name AS sharer FROM reports "
        "JOIN learners ON learners.id = reports.learner_id JOIN users ON users.id = reports.shared_by "
        "WHERE reports.id = ?", (report_id,)).fetchone()
    if not shared:
        abort(404)
    return render_template("report.html", learner_name=shared["learner_name"],
                           report=json.loads(shared["data_json"]), shared=shared)
