import os
import tempfile

import pytest

# Must be set before app.py is imported: it reads them at import time.
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")

import accounts  # noqa: E402
import app as app_module  # noqa: E402
import security  # noqa: E402
from db import migrate  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A test client with its own empty database."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    migrate()
    app_module.app.config["TESTING"] = True
    # Most tests post forms directly; tests/test_security.py turns the forged-post check back on.
    monkeypatch.setitem(app_module.app.config, "CSRF_ENABLED", False)
    for limiter in (security.login_failures_per_account, security.login_failures_per_ip, security.signups_per_ip):
        limiter.hits.clear()
    return app_module.app.test_client()


@pytest.fixture
def outbox(monkeypatch):
    """Captures emails instead of sending them."""
    sent = []
    monkeypatch.setattr(accounts, "send_email", lambda to, subject, body: sent.append(
        {"to": to, "subject": subject, "body": body}))
    return sent


@pytest.fixture
def fake_ai(monkeypatch):
    """Replace the AI calls with instant, free fakes that name the student in the lesson."""
    monkeypatch.setattr(app_module, "generate_syllabus", lambda text, preferred_language="en": {
        "topic_title": "Plants", "subject_domain": "Biology",
        "chapters": [{"id": 1, "title": "Photosynthesis"}, {"id": 2, "title": "Roots"}],
    })

    def fake_chapter(chapter, style, gender, emotion, profile, raw_text, game, preferred_language="en"):
        return {"narration_script": f"Lesson for {profile['student_name']}", "game_items": [],
                "quiz_questions": [{"question": "Q?", "options": ["a", "b"], "correct": 0},
                                   {"question": "R?", "options": ["c", "d"], "correct": 1}]}
    monkeypatch.setattr(app_module, "process_chapter", fake_chapter)
