"""Ready-made CBSE lessons.

The team imports the CBSE chapter list, the AI writes draft lessons in three versions,
and a reviewer approves each one. Students only ever see approved lessons.

    python library.py generate --class 7 --subject Science [--version calm] [--redo]
"""
import csv
import io
import json
from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from accounts import _deny, learner_required
from db import get_db
from utils.lesson_checks import LessonInvalid, clean_chapter

bp = Blueprint("library", __name__)

CLASSES = range(6, 11)
VERSIONS = ("standard", "simplified", "calm")
VERSION_LABELS = {
    "standard": "Standard",
    "simplified": "Simplified (short sentences: dyslexia, ADHD, memory)",
    "calm": "Calm and step-by-step (autism, anxiety, sensory)",
}
GAMES = ("true_false_blitz", "concept_connect", "sequence_sort", "label_match")
QUIZ_SLOTS = 4  # answer options shown per question in the review form

# The learner profile each version is written for (same switches the learning-needs form sets).
VERSION_PROFILES = {
    "standard": {},
    "simplified": {"has_dyslexia": True, "has_adhd": True, "working_memory": True},
    "calm": {"has_autism": True, "autism_literal": True, "autism_routine": True,
             "has_anxiety": True, "anxiety_overwhelm": True, "sensory_sensitive": True},
}
CALM_NEEDS = ("has_autism", "has_anxiety", "sensory_sensitive")
SIMPLIFIED_NEEDS = ("has_dyslexia", "has_adhd", "slow_processing", "working_memory", "has_dyscalculia",
                    "has_dysgraphia", "irlen_syndrome")


def version_for(profile):
    """Which version suits a student. Calm comes first: predictability matters most for those students."""
    profile = profile or {}
    if any(profile.get(need) for need in CALM_NEEDS):
        return "calm"
    if any(profile.get(need) for need in SIMPLIFIED_NEEDS):
        return "simplified"
    return "standard"


def age_range_for_class(class_level):
    return "11-13" if class_level <= 8 else "14-16"


# --- chapter list import ---

CSV_COLUMNS = ("class", "subject", "chapter", "title", "learning_outcomes")


def import_chapters(text):
    """Add or update chapters from CSV text. Returns (number saved, list of row errors)."""
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or [f.strip().lower() for f in reader.fieldnames][:4] != list(CSV_COLUMNS[:4]):
        return 0, ["The first line must be: class,subject,chapter,title,learning_outcomes"]
    rows, errors = [], []
    for line, raw in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if isinstance(v, str)}
        try:
            class_level, chapter_no = int(row.get("class", "")), int(row.get("chapter", ""))
        except ValueError:
            errors.append(f"Line {line}: class and chapter must be whole numbers.")
            continue
        subject, title = row.get("subject", ""), row.get("title", "")
        if class_level not in CLASSES:
            errors.append(f"Line {line}: class must be between 6 and 10.")
        elif not 1 <= chapter_no <= 50:
            errors.append(f"Line {line}: chapter must be between 1 and 50.")
        elif not subject or len(subject) > 50:
            errors.append(f"Line {line}: subject is missing or longer than 50 characters.")
        elif not title or len(title) > 200:
            errors.append(f"Line {line}: title is missing or longer than 200 characters.")
        else:
            rows.append((class_level, subject, chapter_no, title, row.get("learning_outcomes", "")[:2000]))
    if errors:
        return 0, errors  # all or nothing, so a half-imported list never reaches students
    db = get_db()
    db.executemany("""INSERT INTO library_chapters (class_level, subject, chapter_no, title, learning_outcomes)
                      VALUES (?, ?, ?, ?, ?) ON CONFLICT (class_level, subject, chapter_no)
                      DO UPDATE SET title = excluded.title, learning_outcomes = excluded.learning_outcomes""", rows)
    db.commit()
    return len(rows), []


# --- drafts ---

def write_draft(chapter, version):
    """Ask the AI for one version of a chapter and save it as a draft. Raises LessonInvalid or a network error."""
    from utils.ai_processor import process_chapter

    outcomes = [o.strip() for o in chapter["learning_outcomes"].replace("\n", ";").split(";") if o.strip()]
    brief = {
        "id": chapter["chapter_no"],
        "title": chapter["title"],
        "key_concepts": outcomes[:5],
        "difficulty": "beginner",
        "content_slice": (
            f"Write an original lesson for CBSE Class {chapter['class_level']} {chapter['subject']}, "
            f"chapter '{chapter['title']}'. Learning outcomes to cover: {'; '.join(outcomes) or chapter['title']}. "
            "Explain in your own words with everyday Indian examples. Do not copy text from any textbook."
        ),
    }
    profile = {**VERSION_PROFILES[version], "age_range": age_range_for_class(chapter["class_level"])}
    game = GAMES[(chapter["chapter_no"] - 1) % len(GAMES)]
    lesson = process_chapter(brief, "focus", "female", "okay", profile, "", game, preferred_language="en")
    _save_lesson(chapter["id"], version, lesson, "draft", reviewer=None, note=None)


def _save_lesson(chapter_id, version, lesson, status, reviewer, note):
    db = get_db()
    db.execute("""INSERT INTO library_lessons (chapter_id, version, data_json, status, review_note, reviewed_by, reviewed_at)
                  VALUES (?, ?, ?, ?, ?, ?, CASE WHEN ? IS NULL THEN NULL ELSE CURRENT_TIMESTAMP END)
                  ON CONFLICT (chapter_id, version) DO UPDATE SET data_json = excluded.data_json,
                  status = excluded.status, review_note = excluded.review_note, reviewed_by = excluded.reviewed_by,
                  reviewed_at = excluded.reviewed_at, updated_at = CURRENT_TIMESTAMP""",
               (chapter_id, version, json.dumps(lesson), status, note, reviewer, reviewer))
    lesson_id = db.execute("SELECT id FROM library_lessons WHERE chapter_id = ? AND version = ?",
                           (chapter_id, version)).fetchone()[0]
    # Students' saved copies of this lesson are dropped so they pick up the reviewed text.
    db.execute("DELETE FROM chapters WHERE json_extract(data_json, '$.library_lesson_id') = ?", (lesson_id,))
    db.commit()


# --- what students get ---

def approved_chapters(class_level, subject):
    return get_db().execute("""SELECT DISTINCT c.* FROM library_chapters c
                               JOIN library_lessons l ON l.chapter_id = c.id AND l.status = 'approved'
                               WHERE c.class_level = ? AND c.subject = ? ORDER BY c.chapter_no""",
                            (class_level, subject)).fetchall()


def approved_lesson(chapter_id, profile):
    """The best approved version for this student, or None. Prefers their version, then standard."""
    rows = {r["version"]: r for r in get_db().execute(
        "SELECT * FROM library_lessons WHERE chapter_id = ? AND status = 'approved'", (chapter_id,))}
    wanted = version_for(profile)
    for version in (wanted, "standard", *VERSIONS):
        if version in rows:
            return rows[version]
    return None


def catalogue():
    """Classes and subjects that have at least one approved lesson."""
    return get_db().execute("""SELECT c.class_level, c.subject, COUNT(DISTINCT c.id) AS chapters
                               FROM library_chapters c JOIN library_lessons l
                               ON l.chapter_id = c.id AND l.status = 'approved'
                               GROUP BY c.class_level, c.subject ORDER BY c.class_level, c.subject""").fetchall()


# --- reviewer pages ---

def reviewer_required(f):
    """Checked against the database on every request, so removing access takes effect at once."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return _deny("accounts.login", "Please sign in.", 401)
        if session.get("locked"):
            return _deny("accounts.unlock", "Exit student mode first.", 403)
        user = get_db().execute("SELECT is_reviewer FROM users WHERE id = ?", (session["user_id"],)).fetchone()
        if not user or not user["is_reviewer"]:
            abort(403)
        return f(*args, **kwargs)
    return wrapper


@bp.route("/library/review", methods=["GET", "POST"])
@reviewer_required
def review_list():
    errors = []
    if request.method == "POST":
        upload = request.files.get("chapters_csv")
        if not upload or not upload.filename:
            errors = ["Choose a CSV file to upload."]
        else:
            try:
                text = upload.read(1_000_000).decode("utf-8-sig")
            except UnicodeDecodeError:
                text, errors = "", ["Save the file as CSV UTF-8 and try again."]
            if not errors:
                saved, errors = import_chapters(text)
                if saved:
                    flash(f"{saved} chapters saved.")
                    return redirect(url_for("library.review_list"))

    db = get_db()
    class_level = request.args.get("class", type=int)
    subject = request.args.get("subject", "")
    subjects = db.execute("SELECT DISTINCT class_level, subject FROM library_chapters ORDER BY class_level, subject").fetchall()
    chapters, lessons = [], {}
    if class_level and subject:
        chapters = db.execute("SELECT * FROM library_chapters WHERE class_level = ? AND subject = ? ORDER BY chapter_no",
                              (class_level, subject)).fetchall()
        for row in db.execute("""SELECT l.id, l.chapter_id, l.version, l.status FROM library_lessons l
                                 JOIN library_chapters c ON c.id = l.chapter_id
                                 WHERE c.class_level = ? AND c.subject = ?""", (class_level, subject)):
            lessons[(row["chapter_id"], row["version"])] = row
    return render_template("library_review.html", subjects=subjects, chapters=chapters, lessons=lessons,
                           class_level=class_level, subject=subject, versions=VERSIONS,
                           version_labels=VERSION_LABELS, errors=errors), (400 if errors else 200)


def _chapter_or_404(chapter_id):
    chapter = get_db().execute("SELECT * FROM library_chapters WHERE id = ?", (chapter_id,)).fetchone()
    if not chapter:
        abort(404)
    return chapter


@bp.route("/library/review/<int:chapter_id>/<version>/draft", methods=["POST"])
@reviewer_required
def make_draft(chapter_id, version):
    if version not in VERSIONS:
        abort(404)
    chapter = _chapter_or_404(chapter_id)
    try:
        write_draft(chapter, version)
        flash("New draft written. Please review it.")
    except Exception as error:  # AI or network failure: tell the reviewer, keep the old lesson
        from flask import current_app
        current_app.logger.warning("library draft failed: %s", error if isinstance(error, LessonInvalid)
                                   else type(error).__name__)
        flash("The AI couldn't write a usable draft this time. Please try again.")
    return redirect(url_for("library.review_list", **{"class": chapter["class_level"], "subject": chapter["subject"]}))


def _lesson_from_form(lesson, form):
    """Apply the reviewer's edits. Returns the checked lesson, or raises LessonInvalid with a reason to show."""
    lesson = dict(lesson)
    lesson["narration_script"] = form.get("narration_script", "")
    questions = []
    for i in range(len(lesson.get("quiz_questions", [])) + 1):  # +1 is the empty "add a question" slot
        if form.get(f"q{i}_remove") or not form.get(f"q{i}_question", "").strip():
            continue
        options = [form.get(f"q{i}_option{j}", "").strip() for j in range(QUIZ_SLOTS)]
        correct = form.get(f"q{i}_correct", type=int)
        if correct is None or not 0 <= correct < QUIZ_SLOTS or not options[correct]:
            raise LessonInvalid(f"Question {i + 1}: choose which answer is correct.")
        kept = [o for o in options if o]
        if len(kept) < 2 or len(set(kept)) != len(kept):
            raise LessonInvalid(f"Question {i + 1}: give at least two different answers.")
        questions.append({"question": form[f"q{i}_question"], "options": kept, "correct": kept.index(options[correct]),
                          "explanation": form.get(f"q{i}_explanation", "")})
    lesson["quiz_questions"] = questions
    checked = clean_chapter(lesson, lesson.get("game_type", "true_false_blitz"))
    if len(checked["quiz_questions"]) != len(questions):
        raise LessonInvalid("Each question needs at least two different answers.")
    return checked


@bp.route("/library/lessons/<int:lesson_id>", methods=["GET", "POST"])
@reviewer_required
def review_lesson(lesson_id):
    db = get_db()
    row = db.execute("""SELECT l.*, c.class_level, c.subject, c.chapter_no, c.title, c.learning_outcomes
                        FROM library_lessons l JOIN library_chapters c ON c.id = l.chapter_id
                        WHERE l.id = ?""", (lesson_id,)).fetchone()
    if not row:
        abort(404)
    lesson, error = json.loads(row["data_json"]), None
    if request.method == "POST":
        action = request.form.get("action")
        if action == "reject":
            note = request.form.get("review_note", "").strip()[:1000]
            if not note:
                error = "Say briefly what is wrong, so the next draft can be checked for it."
            else:
                _save_lesson(row["chapter_id"], row["version"], lesson, "rejected", session["user_id"], note)
                flash("Lesson rejected. Students won't see it.")
                return redirect(url_for("library.review_list", **{"class": row["class_level"], "subject": row["subject"]}))
        elif action in ("approve", "save"):
            try:
                lesson = _lesson_from_form(lesson, request.form)
                status = "approved" if action == "approve" else "draft"
                _save_lesson(row["chapter_id"], row["version"], lesson, status,
                             session["user_id"] if status == "approved" else None, None)
                flash("Lesson approved. Students can now use it." if status == "approved" else "Draft saved.")
                return redirect(url_for("library.review_list", **{"class": row["class_level"], "subject": row["subject"]}))
            except LessonInvalid as problem:
                error = str(problem)
        else:
            abort(400)
    return render_template("library_lesson.html", row=row, lesson=lesson, error=error, quiz_slots=QUIZ_SLOTS,
                           version_label=VERSION_LABELS[row["version"]]), (400 if error else 200)


# --- student pages ---

def open_topic(db, topic):
    """Put a saved topic into the session so the student can carry on with it."""
    syllabus = json.loads(topic["syllabus_json"] or "{}")
    session["raw_content"] = topic["raw_content"] or ""
    session["ai_data"] = {"syllabus": syllabus,
                          "chapters_generated": json.loads(topic["chapters_generated_json"] or "{}")}
    session["chapter_progress"] = json.loads(topic["chapter_progress_json"] or "{}")
    session["total_xp"] = topic["total_xp"] or 0
    if syllabus.get("source") != "library":
        # Uploaded topics keep the profile they were made with; ready-made ones follow the current profile.
        session["learning_profile"] = json.loads(topic["learning_profile_json"] or "{}")
    session["cognitive_style"] = topic["cognitive_style"] or "focus"
    session["gender"] = topic["gender"] or "female"
    session["emotion"] = topic["emotion"] or "okay"
    session["active_topic_id"] = topic["id"]
    session.modified = True
    db.execute("UPDATE user_topics SET last_accessed = CURRENT_TIMESTAMP WHERE id = ?", (topic["id"],))
    db.commit()


@bp.route("/lessons")
@learner_required
def browse():
    return render_template("library_browse.html", subjects=catalogue())


def _library_topic(db, class_level, subject):
    return db.execute("""SELECT * FROM user_topics WHERE learner_id = ?
                         AND json_extract(syllabus_json, '$.source') = 'library'
                         AND json_extract(syllabus_json, '$.class_level') = ?
                         AND json_extract(syllabus_json, '$.subject') = ?""",
                      (session["learner_id"], class_level, subject)).fetchone()


@bp.route("/lessons/start", methods=["POST"])
@learner_required
def start():
    class_level = request.form.get("class_level", type=int)
    subject = request.form.get("subject", "")
    chapters = approved_chapters(class_level, subject)
    if not chapters:
        flash("Those lessons aren't available yet. Please choose another subject.")
        return redirect(url_for("library.browse"))

    syllabus = {
        "source": "library", "class_level": class_level, "subject": subject,
        "topic_title": f"Class {class_level} {subject}", "subject_domain": subject,
        "chapters": [{"id": c["chapter_no"], "title": c["title"], "subtitle": "",
                      "key_concepts": [o.strip() for o in c["learning_outcomes"].split(";") if o.strip()][:5],
                      "library_chapter_id": c["id"]} for c in chapters],
    }
    db = get_db()
    topic = _library_topic(db, class_level, subject)
    if topic:
        # Same subject again: carry on, with any chapters approved since then added.
        db.execute("UPDATE user_topics SET syllabus_json = ? WHERE id = ?", (json.dumps(syllabus), topic["id"]))
    else:
        db.execute("""INSERT INTO user_topics (user_id, learner_id, topic_title, subject_domain, syllabus_json,
                      raw_content, learning_profile_json, chapter_progress_json, total_xp)
                      VALUES (?, ?, ?, ?, ?, '', ?, '{}', 0)""",
                   (session["user_id"], session["learner_id"], syllabus["topic_title"], subject,
                    json.dumps(syllabus), json.dumps(session.get("learning_profile", {}))))
    db.commit()
    topic = _library_topic(db, class_level, subject)
    open_topic(db, topic)
    return redirect(url_for("chapters"))


def lesson_for_student(chapter, profile):
    """A copy of the approved lesson for one syllabus chapter, or None if none is approved now."""
    row = approved_lesson(chapter.get("library_chapter_id"), profile)
    if not row:
        return None
    lesson = json.loads(row["data_json"])
    lesson["library_lesson_id"] = row["id"]
    return lesson


def _cli(argv):
    import argparse
    from dotenv import load_dotenv

    load_dotenv()
    parser = argparse.ArgumentParser(description="Write draft lessons for reviewers.")
    parser.add_argument("command", choices=["generate"])
    parser.add_argument("--class", dest="class_level", type=int, required=True, choices=list(CLASSES))
    parser.add_argument("--subject", required=True)
    parser.add_argument("--version", choices=VERSIONS)
    parser.add_argument("--redo", action="store_true", help="also rewrite lessons that already exist")
    args = parser.parse_args(argv)
    db = get_db()
    chapters = db.execute("SELECT * FROM library_chapters WHERE class_level = ? AND subject = ? ORDER BY chapter_no",
                          (args.class_level, args.subject)).fetchall()
    if not chapters:
        return "No chapters for that class and subject. Import the chapter list first."
    for chapter in chapters:
        for version in [args.version] if args.version else VERSIONS:
            exists = db.execute("SELECT 1 FROM library_lessons WHERE chapter_id = ? AND version = ?",
                                (chapter["id"], version)).fetchone()
            if exists and not args.redo:
                continue
            try:
                write_draft(chapter, version)
                print(f"Chapter {chapter['chapter_no']} {version}: draft written")
            except Exception as error:
                print(f"Chapter {chapter['chapter_no']} {version}: failed ({type(error).__name__}), run again later")
    return None


if __name__ == "__main__":
    import sys

    sys.exit(_cli(sys.argv[1:]))
