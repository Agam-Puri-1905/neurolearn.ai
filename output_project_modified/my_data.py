"""People's control over their data: download a copy, and delete it for good.

- A teacher or parent can download or delete the data of a student they manage.
- Anyone signed in can download their own data from "My account".
- Anyone can delete their own account. Teachers and parents must first delete or remove their students,
  so no child is left without an adult.
Deleting removes the rows from the live database at once. Backup copies age out within BACKUP_KEEP_DAYS
(see tools/backup_db.py), which the privacy notice states.
"""
import json
from datetime import datetime, timezone

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from accounts import ADULT_ROLES, guardian_required, own_learner
from db import get_db

bp = Blueprint("my_data", __name__)

USER_FIELDS = ("username", "email", "display_name", "user_type", "date_of_birth", "created_at")
LEARNER_FIELDS = ("name", "date_of_birth", "parent_email", "consent_status", "consent_given_by", "consent_at",
                  "camera_allowed", "created_at")


def _json_or_text(value):
    try:
        return json.loads(value) if value else None
    except ValueError:
        return value


def learner_export(db, learner):
    """Everything NeuroLearn holds about one student, in plain JSON."""
    topics = db.execute("SELECT * FROM user_topics WHERE learner_id = ? ORDER BY id", (learner["id"],)).fetchall()
    export = {
        "student": {field: learner[field] for field in LEARNER_FIELDS},
        "learning_profile": _json_or_text(learner["profile_json"]),
        "topics": [],
        "webcam_mood_readings": [dict(r) for r in db.execute(
            "SELECT topic_id, chapter_id, emotion_state, confidence, timestamp FROM emotion_logs "
            "WHERE learner_id = ? ORDER BY id", (learner["id"],))],
        "reports_shared": [{"sent_to": r["sent_to"], "note": r["note"], "created_at": r["created_at"],
                            "report": _json_or_text(r["data_json"])} for r in db.execute(
            "SELECT * FROM reports WHERE learner_id = ? ORDER BY id", (learner["id"],))],
    }
    for topic in topics:
        export["topics"].append({
            "title": topic["topic_title"], "subject": topic["subject_domain"],
            "uploaded_material": topic["raw_content"] or None,
            "progress": _json_or_text(topic["chapter_progress_json"]), "points": topic["total_xp"],
            "started": topic["created_at"], "last_used": topic["last_accessed"],
            "lessons": [_json_or_text(c["data_json"]) for c in db.execute(
                "SELECT data_json FROM chapters WHERE topic_id = ? ORDER BY chapter_id", (topic["id"],))],
        })
    if learner["user_id"]:
        user = db.execute("SELECT * FROM users WHERE id = ?", (learner["user_id"],)).fetchone()
        if user:
            export["account"] = {field: user[field] for field in USER_FIELDS}
    return export


def delete_learner(db, learner_id):
    """Remove a student and everything about them (their own login too, if they have one)."""
    learner = db.execute("SELECT * FROM learners WHERE id = ?", (learner_id,)).fetchone()
    if not learner:
        return
    topic_ids = [r["id"] for r in db.execute("SELECT id FROM user_topics WHERE learner_id = ?", (learner_id,))]
    for topic_id in topic_ids:
        db.execute("DELETE FROM chapters WHERE topic_id = ?", (topic_id,))
    db.execute("DELETE FROM user_topics WHERE learner_id = ?", (learner_id,))
    db.execute("DELETE FROM emotion_logs WHERE learner_id = ?", (learner_id,))
    db.execute("DELETE FROM reports WHERE learner_id = ?", (learner_id,))
    db.execute("DELETE FROM learners WHERE id = ?", (learner_id,))
    if learner["user_id"]:
        _delete_user_rows(db, learner["user_id"])
    db.commit()


def _delete_user_rows(db, user_id):
    # Older rows saved before learner ids existed are tied to the account only.
    for (topic_id,) in db.execute("SELECT id FROM user_topics WHERE user_id = ?", (user_id,)).fetchall():
        db.execute("DELETE FROM chapters WHERE topic_id = ?", (topic_id,))
    db.execute("DELETE FROM user_topics WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM emotion_logs WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM reports WHERE shared_by = ?", (user_id,))
    db.execute("UPDATE library_lessons SET reviewed_by = NULL WHERE reviewed_by = ?", (user_id,))
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))


def _download(data, name):
    data = {"exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "exported_by": "NeuroLearn", **data}
    return Response(json.dumps(data, indent=2, ensure_ascii=False, default=str), mimetype="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}"',
                             "Cache-Control": "no-store"})


def _safe_filename(text):
    return "".join(ch for ch in text.lower() if ch.isalnum())[:30] or "student"


# --- A teacher or parent, for one of their students ---

@bp.route("/students/<int:learner_id>/data")
@guardian_required
def student_data(learner_id):
    learner = own_learner(learner_id)
    if not learner:
        abort(404)
    return _download(learner_export(get_db(), learner), f"neurolearn-{_safe_filename(learner['name'])}.json")


@bp.route("/students/<int:learner_id>/delete", methods=["GET", "POST"])
@guardian_required
def delete_student(learner_id):
    learner = own_learner(learner_id)
    if not learner:
        abort(404)
    error = None
    if request.method == "POST":
        if request.form.get("confirm_name", "").strip().casefold() == learner["name"].strip().casefold():
            delete_learner(get_db(), learner_id)
            flash(f"{learner['name']} and all their learning data have been deleted.")
            return redirect(url_for("accounts.students"))
        error = f"To confirm, type the student's name exactly: {learner['name']}"
    return render_template("delete_student.html", learner=learner, error=error), 400 if error else 200


# --- Anyone, for their own account ---

def _signed_in_user():
    if not session.get("user_id") or session.get("locked"):
        return None
    return get_db().execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()


@bp.route("/account")
def account():
    user = _signed_in_user()
    if not user:
        return redirect(url_for("accounts.unlock" if session.get("locked") else "accounts.login"))
    students = get_db().execute("SELECT COUNT(*) FROM learners WHERE guardian_id = ?", (user["id"],)).fetchone()[0]
    return render_template("account.html", user=user, students=students, error=None)


@bp.route("/account/data")
def account_data():
    user = _signed_in_user()
    if not user:
        abort(404)
    db = get_db()
    data = {"account": {field: user[field] for field in USER_FIELDS}}
    if user["user_type"] in ADULT_ROLES:
        data["students_you_manage"] = [r["name"] for r in db.execute(
            "SELECT name FROM learners WHERE guardian_id = ? ORDER BY name", (user["id"],))]
        data["note"] = "Download each student's data from My students."
    else:
        learner = db.execute("SELECT * FROM learners WHERE user_id = ?", (user["id"],)).fetchone()
        if learner:
            data.update(learner_export(db, learner))
    return _download(data, f"neurolearn-{_safe_filename(user['username'])}.json")


@bp.route("/account/delete", methods=["POST"])
def delete_account():
    user = _signed_in_user()
    if not user:
        abort(404)
    db = get_db()
    students = db.execute("SELECT COUNT(*) FROM learners WHERE guardian_id = ?", (user["id"],)).fetchone()[0]
    if students:
        return render_template("account.html", user=user, students=students,
                               error="Please delete your students first, from My students."), 400
    if request.form.get("confirm") != "DELETE" or \
            not check_password_hash(user["password_hash"], request.form.get("password", "")):
        return render_template("account.html", user=user, students=students,
                               error='Type DELETE in capital letters and enter your password to confirm.'), 400
    learner = db.execute("SELECT id FROM learners WHERE user_id = ?", (user["id"],)).fetchone()
    if learner:
        delete_learner(db, learner["id"])   # also removes the login
    else:
        _delete_user_rows(db, user["id"])
        db.commit()
    session.clear()
    flash("Your account and its data have been deleted.")
    return redirect(url_for("index"))
