"""SQLite access and schema migrations.

Each migration is an (upgrade, downgrade) pair of SQL scripts. The database's
PRAGMA user_version records how many have been applied.

    python db.py migrate            apply all pending migrations
    python db.py rollback <number>  undo migrations until user_version == number
    python db.py reviewer <username> on|off   let a teacher/parent account review ready-made lessons
"""
import os
import sqlite3
import sys

# Tables that existed before migrations were introduced.
BASELINE = """
CREATE TABLE IF NOT EXISTS leaderboard (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT, topic TEXT, score INTEGER, xp INTEGER, badge TEXT
);
CREATE TABLE IF NOT EXISTS chapters (
    id TEXT PRIMARY KEY,
    topic_id TEXT,
    data_json TEXT
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    display_name TEXT,
    user_type TEXT DEFAULT 'child',
    age_range TEXT DEFAULT '11-13',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS user_topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    topic_title TEXT,
    subject_domain TEXT,
    syllabus_json TEXT,
    raw_content TEXT,
    learning_profile_json TEXT DEFAULT '{}',
    cognitive_style TEXT DEFAULT 'focus',
    gender TEXT DEFAULT 'female',
    emotion TEXT DEFAULT 'okay',
    chapter_progress_json TEXT DEFAULT '{}',
    total_xp INTEGER DEFAULT 0,
    chapters_generated_json TEXT DEFAULT '{}',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_accessed TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS emotion_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    topic_id INTEGER,
    chapter_id INTEGER,
    emotion_state TEXT,
    confidence REAL DEFAULT 0,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);
"""

# A learner is the child who studies. They either have their own login (user_id)
# or are managed by a teacher/parent account (guardian_id).
# learner_id columns added to existing tables have no REFERENCES clause because
# SQLite cannot drop a column that is part of a foreign key, which would block rollback.
ACCOUNTS_UP = """
ALTER TABLE users ADD COLUMN date_of_birth TEXT;
ALTER TABLE users ADD COLUMN pin_hash TEXT;
UPDATE users SET user_type = 'student' WHERE user_type = 'child';
CREATE TABLE learners (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER UNIQUE REFERENCES users(id),
    guardian_id INTEGER REFERENCES users(id),
    name TEXT NOT NULL,
    date_of_birth TEXT NOT NULL,
    parent_email TEXT,
    consent_status TEXT NOT NULL
        CHECK (consent_status IN ('not_needed', 'pending', 'approved', 'declined')),
    consent_given_by TEXT,
    consent_at TIMESTAMP,
    camera_allowed INTEGER NOT NULL DEFAULT 0,
    profile_json TEXT NOT NULL DEFAULT '{}',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE user_topics ADD COLUMN learner_id INTEGER;
ALTER TABLE emotion_logs ADD COLUMN learner_id INTEGER;
"""
ACCOUNTS_DOWN = """
ALTER TABLE emotion_logs DROP COLUMN learner_id;
ALTER TABLE user_topics DROP COLUMN learner_id;
DROP TABLE learners;
UPDATE users SET user_type = 'child' WHERE user_type = 'student';
ALTER TABLE users DROP COLUMN pin_hash;
ALTER TABLE users DROP COLUMN date_of_birth;
"""

# Lessons were stored by chapter number alone, so every student shared one list and
# starting a topic wiped everyone's lessons. Now each lesson belongs to one topic.
# Stored lessons are a regenerable cache, so they are not carried across in either direction.
# The public leaderboard is removed: it showed children's names to everyone.
LESSONS_UP = """
DROP TABLE chapters;
CREATE TABLE chapters (
    topic_id INTEGER NOT NULL,
    chapter_id INTEGER NOT NULL,
    data_json TEXT NOT NULL,
    PRIMARY KEY (topic_id, chapter_id)
);
DROP TABLE leaderboard;
"""
LESSONS_DOWN = """
DROP TABLE chapters;
CREATE TABLE chapters (id TEXT PRIMARY KEY, topic_id TEXT, data_json TEXT);
CREATE TABLE leaderboard (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT, topic TEXT, score INTEGER, xp INTEGER, badge TEXT
);
"""

# A report is a snapshot a teacher sends to a parent, so the parent sees exactly what was shared.
REPORTS_UP = """
CREATE TABLE reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    learner_id INTEGER NOT NULL REFERENCES learners(id),
    shared_by INTEGER NOT NULL REFERENCES users(id),
    sent_to TEXT NOT NULL,
    note TEXT,
    data_json TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""
REPORTS_DOWN = "DROP TABLE reports;"

# Ready-made lessons: a CBSE chapter list, and per chapter up to three lesson versions that the
# team reviews before any student sees them. Reviewers are flagged from the terminal only.
LIBRARY_UP = """
ALTER TABLE users ADD COLUMN is_reviewer INTEGER NOT NULL DEFAULT 0;
CREATE TABLE library_chapters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    class_level INTEGER NOT NULL CHECK (class_level BETWEEN 6 AND 10),
    subject TEXT NOT NULL,
    chapter_no INTEGER NOT NULL,
    title TEXT NOT NULL,
    learning_outcomes TEXT NOT NULL DEFAULT '',
    UNIQUE (class_level, subject, chapter_no)
);
CREATE TABLE library_lessons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter_id INTEGER NOT NULL REFERENCES library_chapters(id),
    version TEXT NOT NULL CHECK (version IN ('standard', 'simplified', 'calm')),
    data_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved', 'rejected')),
    review_note TEXT,
    reviewed_by INTEGER REFERENCES users(id),
    reviewed_at TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (chapter_id, version)
);
"""
LIBRARY_DOWN = """
DROP TABLE library_lessons;
DROP TABLE library_chapters;
ALTER TABLE users DROP COLUMN is_reviewer;
"""

MIGRATIONS = [
    (ACCOUNTS_UP, ACCOUNTS_DOWN),
    (LESSONS_UP, LESSONS_DOWN),
    (REPORTS_UP, REPORTS_DOWN),
    (LIBRARY_UP, LIBRARY_DOWN),
]


def get_db():
    conn = sqlite3.connect(os.getenv("DATABASE_PATH", "neurolearn.db"))
    conn.row_factory = sqlite3.Row
    return conn


def _version(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


def _apply(db, script, new_version):
    # One transaction per migration: a failure leaves the database unchanged.
    db.executescript(f"BEGIN; {script} PRAGMA user_version = {new_version}; COMMIT;")


def migrate():
    db = get_db()
    if _version(db) == 0:
        db.executescript(BASELINE)
    for number in range(_version(db) + 1, len(MIGRATIONS) + 1):
        _apply(db, MIGRATIONS[number - 1][0], number)
    db.close()


def rollback(target):
    db = get_db()
    for number in range(_version(db), target, -1):
        _apply(db, MIGRATIONS[number - 1][1], number - 1)
    db.close()


def set_reviewer(username, allowed):
    """Returns False if there is no teacher or parent account with that username."""
    db = get_db()
    changed = db.execute("UPDATE users SET is_reviewer = ? WHERE username = ? AND user_type IN ('teacher', 'parent')",
                         (1 if allowed else 0, username)).rowcount
    db.commit()
    db.close()
    return bool(changed)


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    if sys.argv[1:2] == ["migrate"]:
        migrate()
    elif sys.argv[1:2] == ["rollback"] and len(sys.argv) == 3:
        rollback(int(sys.argv[2]))
    elif sys.argv[1:2] == ["reviewer"] and len(sys.argv) == 4 and sys.argv[3] in ("on", "off"):
        if not set_reviewer(sys.argv[2], sys.argv[3] == "on"):
            sys.exit("No teacher or parent account with that username.")
        print("Reviewer access", sys.argv[3])
    else:
        sys.exit("Usage: python db.py migrate | rollback <number> | reviewer <username> on|off")
    print("Database is at version", _version(get_db()))
