"""Accounts: sign-up, login, parent consent, managed students and PIN-locked student mode.

Two sections:
- Students sign up themselves. Under 18, a parent approves the account by email first.
- Teachers and parents add students, fill in their learning profile, then hand the device
  over in "student mode", which only the adult's PIN can exit.
"""
import json
import os
import re
import time
from datetime import date
from functools import wraps

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db
from security import login_failures_per_account, login_failures_per_ip, signups_per_ip, wait_message
from utils.mailer import EmailNotSent, send_email

bp = Blueprint("accounts", __name__)

ADULT_ROLES = ("parent", "teacher")
CAN_LEARN = ("approved", "not_needed")
CONSENT_LINK_MAX_AGE = 7 * 24 * 3600
RESEND_WAIT_SECONDS = 5 * 60
PIN_MAX_ATTEMPTS = 5
PIN_LOCKOUT_SECONDS = 15 * 60
# One learner's in-progress work. Cleared whenever the active learner changes so data never carries over.
LEARNING_KEYS = (
    "ai_data", "chapter_progress", "raw_content", "word_count", "active_topic_id", "total_xp",
    "learning_profile", "cognitive_style", "gender", "emotion", "preferred_language",
    "student_name", "age_range", "camera_allowed",
)


@bp.app_context_processor
def _template_globals():
    # today: max value for date-of-birth fields. support_email: shown to parents for data requests.
    # page_experience: lively, balanced or calm for a signed-in student (sets how bright the page is); lively otherwise.
    from utils.scenes import experience_for   # here, not at the top: utils.scenes loads the AI module
    page_experience = experience_for(session.get("learning_profile")) if session.get("learner_id") else "lively"
    return {"today": date.today().isoformat(), "support_email": os.getenv("SUPPORT_EMAIL"),
            "page_experience": page_experience}


# --- Helpers ---

def age_on(dob, today):
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def age_range_for(age):
    """Map an age to the bands the lesson prompts understand (see utils/ai_processor.py)."""
    for upper, band in ((7, "5-7"), (10, "8-10"), (13, "11-13"), (16, "14-16")):
        if age <= upper:
            return band
    return "16-18"


def parse_dob(text):
    """Return (date, None) for a valid date of birth, else (None, error message)."""
    try:
        dob = date.fromisoformat(text or "")
    except ValueError:
        return None, "Please enter a valid date of birth."
    if dob > date.today() or age_on(dob, date.today()) > 120:
        return None, "Please enter a valid date of birth."
    return dob, None


def valid_email(text):
    return len(text) <= 254 and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text) is not None


def _wants_json():
    # API calls and the page scripts' fetch() calls expect JSON errors, not a redirect to an HTML page.
    return request.path.startswith("/api/") or request.path == "/upload" or request.is_json


def own_learner(learner_id):
    """The learner if the signed-in teacher/parent manages them, else None."""
    return get_db().execute(
        "SELECT * FROM learners WHERE id = ? AND guardian_id = ?", (learner_id, session.get("user_id"))
    ).fetchone()


def _current_user():
    return get_db().execute("SELECT * FROM users WHERE id = ?", (session.get("user_id"),)).fetchone()


def _enter_learner(learner, locked):
    leave_learner()
    age_range = age_range_for(age_on(date.fromisoformat(learner["date_of_birth"]), date.today()))
    profile = json.loads(learner["profile_json"] or "{}")
    profile.update(student_name=learner["name"], age_range=age_range)
    session.update(
        learner_id=learner["id"], locked=locked, student_name=learner["name"],
        age_range=age_range, learning_profile=profile, camera_allowed=bool(learner["camera_allowed"]),
    )


def leave_learner():
    for key in LEARNING_KEYS + ("learner_id", "locked"):
        session.pop(key, None)


def _start_session(user):
    session.clear()
    session.update(
        user_id=user["id"], username=user["username"],
        display_name=user["display_name"], user_type=user["user_type"],
        is_reviewer=bool(user["is_reviewer"]),  # only shows the nav link; pages re-check the database
    )


# --- Access control ---

def _deny(endpoint, message, status):
    if _wants_json():
        return jsonify({"error": message}), status
    return redirect(url_for(endpoint))


def learner_required(f):
    """Pages for studying: need a signed-in account with an active, approved learner."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return _deny("accounts.login", "Please sign in.", 401)
        if not session.get("learner_id"):
            if session.get("user_type") in ADULT_ROLES:
                return _deny("accounts.students", "Choose a student first.", 403)
            return _deny("accounts.consent_waiting", "Waiting for parent approval.", 403)
        return f(*args, **kwargs)
    return wrapper


def guardian_required(f):
    """Teacher/parent pages: closed while a child is using the device in student mode."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return _deny("accounts.login", "Please sign in.", 401)
        if session.get("user_type") not in ADULT_ROLES:
            return _deny("dashboard", "Only teachers and parents can do this.", 403)
        if session.get("locked"):
            return _deny("accounts.unlock", "Exit student mode first.", 403)
        return f(*args, **kwargs)
    return wrapper


# --- Parent consent ---

def _consent_token(learner_id):
    return URLSafeTimedSerializer(current_app.secret_key, salt="parent-consent").dumps(learner_id)


def _learner_from_token(token):
    serializer = URLSafeTimedSerializer(current_app.secret_key, salt="parent-consent")
    return serializer.loads(token, max_age=CONSENT_LINK_MAX_AGE)


def send_consent_email(learner, added_by=None):
    """Email the parent an approval link. Returns False if the email could not be sent."""
    name = learner["name"]
    link = url_for("accounts.consent", token=_consent_token(learner["id"]), _external=True)
    intro = f"{added_by} has added {name} to NeuroLearn" if added_by else f"{name} has signed up for NeuroLearn"
    body = (
        f"Hello,\n\n{intro}, a learning app that adapts lessons to how each student learns.\n\n"
        f"Because {name} is under 18, a parent or guardian needs to approve the account "
        "before they can start learning.\n\n"
        f"Review and approve here (the link works for 7 days):\n{link}\n\n"
        "If you don't know this student, ignore this email. The account stays inactive.\n"
    )
    try:
        send_email(learner["parent_email"], f"Please approve {name}'s NeuroLearn account", body)
        return True
    except EmailNotSent as error:
        current_app.logger.warning("Consent email for learner %s not sent: %s", learner["id"], error)
        return False


@bp.route("/consent/<token>", methods=["GET", "POST"])
def consent(token):
    try:
        learner_id = _learner_from_token(token)
    except SignatureExpired:
        return render_template("consent.html", problem="expired"), 410
    except BadSignature:
        return render_template("consent.html", problem="invalid"), 404

    db = get_db()
    learner = db.execute("SELECT * FROM learners WHERE id = ?", (learner_id,)).fetchone()
    if not learner:
        return render_template("consent.html", problem="invalid"), 404
    if learner["consent_status"] != "pending":
        return render_template("consent.html", learner=learner, problem="decided")

    if request.method == "POST":
        guardian_name = request.form.get("guardian_name", "").strip()[:100]
        if request.form.get("decision") == "decline":
            db.execute(
                "UPDATE learners SET consent_status = 'declined', consent_given_by = ?, "
                "consent_at = CURRENT_TIMESTAMP WHERE id = ?", (guardian_name or None, learner_id))
            db.commit()
            return render_template("consent.html", learner=learner, done="declined")
        if not request.form.get("confirm_guardian") or len(guardian_name) < 2:
            return render_template(
                "consent.html", learner=learner, token=token,
                error="Please type your full name and tick the box to confirm you are the parent or guardian.",
            ), 400
        db.execute(
            "UPDATE learners SET consent_status = 'approved', consent_given_by = ?, "
            "consent_at = CURRENT_TIMESTAMP, camera_allowed = ? WHERE id = ?",
            (guardian_name, 1 if request.form.get("allow_camera") else 0, learner_id))
        db.commit()
        return render_template("consent.html", learner=learner, done="approved")

    return render_template("consent.html", learner=learner, token=token)


@bp.route("/consent/waiting", methods=["GET", "POST"])
def consent_waiting():
    if not session.get("user_id"):
        return redirect(url_for("accounts.login"))
    db = get_db()
    learner = db.execute("SELECT * FROM learners WHERE user_id = ?", (session["user_id"],)).fetchone()
    if not learner:
        return redirect(url_for("dashboard"))
    if learner["consent_status"] in CAN_LEARN:
        _enter_learner(learner, locked=False)
        return redirect(url_for("dashboard"))

    if request.method == "POST" and learner["consent_status"] == "pending":
        new_email = request.form.get("parent_email", "").strip().lower()
        if new_email:
            own_email = _current_user()["email"]
            if not valid_email(new_email) or new_email == own_email:
                flash("Please enter your parent's email address (not your own).")
                return redirect(url_for("accounts.consent_waiting"))
            db.execute("UPDATE learners SET parent_email = ? WHERE id = ?", (new_email, learner["id"]))
            db.commit()
            learner = db.execute("SELECT * FROM learners WHERE id = ?", (learner["id"],)).fetchone()
        if time.time() - session.get("consent_sent_at", 0) < RESEND_WAIT_SECONDS:
            flash("We've just sent an email. Please wait a few minutes before sending another.")
        elif send_consent_email(learner):
            session["consent_sent_at"] = time.time()
            flash("Email sent. Ask your parent to check their inbox (and spam folder).")
        else:
            flash("We couldn't send the email right now. Please try again later.")
        return redirect(url_for("accounts.consent_waiting"))

    return render_template("consent_waiting.html", learner=learner)


# --- Sign-up and login ---

@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    role = request.values.get("role", "student")
    role = "student" if role == "child" else role  # older links used "child"
    if role not in ("student",) + ADULT_ROLES:
        role = "student"
    if request.method == "GET":
        return render_template("signup.html", role=role, errors=[], form={})

    form = request.form.to_dict()
    wait = signups_per_ip.blocked(request.remote_addr)
    if wait:
        return render_template("signup.html", role=role, errors=[wait_message(wait)], form=form), 429
    signups_per_ip.hit(request.remote_addr)   # every try counts, so no one can test thousands of emails
    username = form.get("username", "").strip()
    email = form.get("email", "").strip().lower()
    display_name = form.get("display_name", "").strip()[:60] or username
    password = form.get("password", "")
    parent_email = form.get("parent_email", "").strip().lower()
    dob, dob_error = parse_dob(form.get("date_of_birth"))

    errors = []
    if "@" in username:
        # People often type their email here. Move it to the Email box and suggest a username from it.
        suggestion = re.sub(r"[^A-Za-z0-9_.-]", "", username.split("@")[0])[:30]
        if not email:
            form["email"] = username.lower()
        if len(suggestion) >= 3:
            form["username"] = suggestion
        errors.append("Your username can't be an email address. Your email goes in the Email box. "
                      + ("We've suggested a username for you; change it if you like." if len(suggestion) >= 3
                         else "Choose a short username, for example riya_7."))
    elif " " in username:
        errors.append("Usernames can't have spaces. Use a dot or underscore instead, for example riya_sharma.")
    elif not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", username):
        errors.append("Username must be 3 to 30 letters, numbers, dots, dashes or underscores.")
    if not valid_email(email):
        errors.append("Please enter a valid email address.")
    if len(password) < 8:
        errors.append("Password must be at least 8 characters.")
    if password != form.get("confirm_password", ""):
        errors.append("Passwords do not match.")
    if dob_error:
        errors.append(dob_error)

    needs_consent = False
    if dob:
        age = age_on(dob, date.today())
        if role in ADULT_ROLES and age < 18:
            errors.append("Teacher and parent accounts are for adults (18 or older).")
        needs_consent = role == "student" and age < 18
        if needs_consent and not valid_email(parent_email):
            errors.append("Students under 18 need a parent's email address so a parent can approve the account.")
        elif needs_consent and parent_email == email:
            errors.append("Your parent's email must be different from your own.")

    db = get_db()
    if not errors:
        if db.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            errors.append("That username is taken. Please choose another.")
        if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            errors.append("An account with this email already exists. Try signing in.")
    if errors:
        return render_template("signup.html", role=role, errors=errors, form=form), 400

    user_id = db.execute(
        "INSERT INTO users (username, email, password_hash, display_name, user_type, date_of_birth, age_range) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (username, email, generate_password_hash(password), display_name, role,
         dob.isoformat(), age_range_for(age_on(dob, date.today()))),
    ).lastrowid
    learner = None
    if role == "student":
        learner_id = db.execute(
            "INSERT INTO learners (user_id, name, date_of_birth, parent_email, consent_status) VALUES (?, ?, ?, ?, ?)",
            (user_id, display_name, dob.isoformat(), parent_email if needs_consent else None,
             "pending" if needs_consent else "not_needed"),
        ).lastrowid
        learner = db.execute("SELECT * FROM learners WHERE id = ?", (learner_id,)).fetchone()
    db.commit()

    _start_session(db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())
    if role in ADULT_ROLES:
        return redirect(url_for("accounts.students"))
    if needs_consent:
        if send_consent_email(learner):
            session["consent_sent_at"] = time.time()
        else:
            flash("Your account is created, but we couldn't email your parent yet. Use 'Send the email again' below.")
        return redirect(url_for("accounts.consent_waiting"))
    _enter_learner(learner, locked=False)
    return redirect(url_for("dashboard"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    if request.method == "GET":
        return render_template("login.html", error=None, login_id="")

    login_id = request.form.get("login_id", "").strip()
    account_key, ip_key = "login:" + login_id.lower(), request.remote_addr
    wait = login_failures_per_account.blocked(account_key) or login_failures_per_ip.blocked(ip_key)
    if wait:
        return render_template("login.html", login_id=login_id, error=wait_message(wait)), 429
    db = get_db()
    user = db.execute(
        "SELECT * FROM users WHERE username = ? OR email = ?", (login_id, login_id.lower())
    ).fetchone()
    if not user or not check_password_hash(user["password_hash"], request.form.get("password", "")):
        login_failures_per_account.hit(account_key)
        login_failures_per_ip.hit(ip_key)
        return render_template(
            "login.html", login_id=login_id,
            error="That username or email and password don't match. Please try again.",
        ), 401
    login_failures_per_account.clear(account_key)

    if user["user_type"] in ADULT_ROLES:
        _start_session(user)
        return redirect(url_for("accounts.students"))
    learner = db.execute("SELECT * FROM learners WHERE user_id = ?", (user["id"],)).fetchone()
    if not learner:
        return render_template(
            "login.html", login_id=login_id,
            error="This account was made before date-of-birth checks were added. Please create a new account.",
        ), 403
    _start_session(user)
    if learner["consent_status"] not in CAN_LEARN:
        return redirect(url_for("accounts.consent_waiting"))
    _enter_learner(learner, locked=False)
    return redirect(url_for("dashboard"))


# --- Teacher / parent section ---

@bp.route("/students")
@guardian_required
def students():
    learners = get_db().execute(
        "SELECT * FROM learners WHERE guardian_id = ? ORDER BY name", (session["user_id"],)
    ).fetchall()
    return render_template("students.html", learners=learners, can_learn=CAN_LEARN)


@bp.route("/students/new", methods=["GET", "POST"])
@guardian_required
def add_student():
    is_teacher = session["user_type"] == "teacher"
    if request.method == "GET":
        return render_template("student_new.html", is_teacher=is_teacher, errors=[], form={})

    form = request.form
    name = form.get("name", "").strip()
    parent_email = form.get("parent_email", "").strip().lower()
    dob, dob_error = parse_dob(form.get("date_of_birth"))
    errors = []
    if not 2 <= len(name) <= 60:
        errors.append("Please enter the student's name (2 to 60 characters).")
    if dob_error:
        errors.append(dob_error)
    minor = dob is not None and age_on(dob, date.today()) < 18
    if is_teacher and minor:
        if not valid_email(parent_email):
            errors.append("Please enter a parent's email address. We'll ask them to approve the account.")
        elif parent_email == _current_user()["email"]:
            errors.append("Please enter the parent's email, not your own.")
    if not is_teacher and not form.get("confirm_guardian"):
        errors.append("Please confirm you are this student's parent or legal guardian.")
    if errors:
        return render_template("student_new.html", is_teacher=is_teacher, errors=errors, form=form), 400

    if not minor:
        status, given_by = "not_needed", None
    elif is_teacher:
        status, given_by = "pending", None
    else:
        status, given_by = "approved", session.get("display_name")
    db = get_db()
    learner_id = db.execute(
        "INSERT INTO learners (guardian_id, name, date_of_birth, parent_email, consent_status, "
        "consent_given_by, consent_at, camera_allowed) VALUES (?, ?, ?, ?, ?, ?, "
        "CASE WHEN ? = 'approved' THEN CURRENT_TIMESTAMP END, ?)",
        (session["user_id"], name, dob.isoformat(), parent_email if is_teacher and minor else None,
         status, given_by, status, 1 if (not is_teacher and form.get("allow_camera")) else 0),
    ).lastrowid
    db.commit()
    if status == "pending":
        learner = db.execute("SELECT * FROM learners WHERE id = ?", (learner_id,)).fetchone()
        if send_consent_email(learner, added_by=session.get("display_name")):
            flash(f"We've emailed {name}'s parent to approve the account.")
        else:
            flash(f"{name} was added, but we couldn't email their parent yet. Use 'Resend email' on their card.")
    return redirect(url_for("parent_form", learner_id=learner_id))


@bp.route("/students/<int:learner_id>/resend", methods=["POST"])
@guardian_required
def resend_consent(learner_id):
    learner = own_learner(learner_id)
    if not learner:
        abort(404)
    if learner["consent_status"] == "pending":
        sent = send_consent_email(learner, added_by=session.get("display_name"))
        flash("Email sent to the parent." if sent else "We couldn't send the email. Please try again later.")
    return redirect(url_for("accounts.students"))


@bp.route("/students/<int:learner_id>/start", methods=["POST"])
@guardian_required
def start_student(learner_id):
    learner = own_learner(learner_id)
    if not learner:
        abort(404)
    if learner["consent_status"] not in CAN_LEARN:
        flash(f"{learner['name']} can start once a parent approves the account.")
        return redirect(url_for("accounts.students"))
    if not _current_user()["pin_hash"]:
        return redirect(url_for("accounts.set_pin", learner_id=learner_id))
    _enter_learner(learner, locked=True)
    return redirect(url_for("dashboard"))


@bp.route("/pin", methods=["GET", "POST"])
@guardian_required
def set_pin():
    learner_id = request.values.get("learner_id", type=int)
    if request.method == "POST":
        pin = request.form.get("pin", "")
        error = None
        if not re.fullmatch(r"\d{4,6}", pin):
            error = "Your PIN must be 4 to 6 digits."
        elif pin != request.form.get("confirm_pin"):
            error = "The two PINs don't match."
        if error:
            return render_template("pin.html", mode="set", learner_id=learner_id, error=error), 400
        db = get_db()
        db.execute("UPDATE users SET pin_hash = ? WHERE id = ?", (generate_password_hash(pin), session["user_id"]))
        db.commit()
        learner = own_learner(learner_id) if learner_id else None
        if learner and learner["consent_status"] in CAN_LEARN:
            _enter_learner(learner, locked=True)
            return redirect(url_for("dashboard"))
        flash("PIN saved.")
        return redirect(url_for("accounts.students"))
    return render_template("pin.html", mode="set", learner_id=learner_id, error=None)


@bp.route("/unlock", methods=["GET", "POST"])
def unlock():
    if not session.get("locked"):
        return redirect(url_for("accounts.students"))
    error, status = None, 200
    wait = session.get("pin_locked_until", 0) - time.time()
    if wait > 0:
        error, status = (f"Too many wrong tries. Try again in {int(wait // 60) + 1} minutes, "
                         "or sign out and sign in again with your password."), 429
    elif request.method == "POST":
        if check_password_hash(_current_user()["pin_hash"], request.form.get("pin", "")):
            leave_learner()
            session.pop("pin_failures", None)
            return redirect(url_for("accounts.students"))
        failures = session.get("pin_failures", 0) + 1
        session["pin_failures"] = failures
        if failures >= PIN_MAX_ATTEMPTS:
            session["pin_failures"] = 0
            session["pin_locked_until"] = time.time() + PIN_LOCKOUT_SECONDS
            error, status = ("Too many wrong tries. Try again in 15 minutes, "
                             "or sign out and sign in again with your password."), 429
        else:
            error = f"That PIN isn't right. {PIN_MAX_ATTEMPTS - failures} tries left."
    return render_template("pin.html", mode="unlock", error=error), status
