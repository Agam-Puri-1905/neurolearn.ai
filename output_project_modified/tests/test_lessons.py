"""Each student's lessons are stored separately (regression: one shared chapter list for everyone)."""
import pytest

import app as app_module
from helpers import signup


@pytest.fixture
def fake_ai(monkeypatch):
    """Replace the AI calls with instant, free fakes that name the student in the lesson."""
    monkeypatch.setattr(app_module, "generate_syllabus", lambda text, preferred_language="en": {
        "topic_title": "Plants", "subject_domain": "Biology",
        "chapters": [{"id": 1, "title": "Photosynthesis"}, {"id": 2, "title": "Roots"}],
    })

    def fake_chapter(chapter, style, gender, emotion, profile, raw_text, game, preferred_language="en"):
        return {"narration_script": f"Lesson for {profile['student_name']}", "game_items": [],
                "quiz_questions": [{"question": "Q?", "options": ["a", "b"], "correct": 0}]}
    monkeypatch.setattr(app_module, "process_chapter", fake_chapter)


def start_topic(client):
    client.post("/upload", data={"content_type": "text", "text_input": "Plants make food from light."})
    client.post("/onboarding", json={"style": "focus"})
    assert client.post("/api/init-pipeline").get_json()["success"]
    assert client.post("/api/generate-chapter/1").status_code == 200


def lesson_page(client, chapter=1):
    return client.get(f"/learn/{chapter}").get_data(as_text=True)


def test_two_students_at_once_each_see_their_own_lesson(client, fake_ai, outbox):
    anna = client
    ben = client.application.test_client()
    signup(anna, username="anna", email="anna@example.com")
    signup(ben, username="ben", email="ben@example.com")

    start_topic(anna)
    start_topic(ben)

    assert "Lesson for Anna" in lesson_page(anna)
    assert "Lesson for Ben" in lesson_page(ben)
    assert "Lesson for Ben" not in lesson_page(anna)


def test_lessons_survive_another_student_starting_a_topic(client, fake_ai, outbox):
    anna = client
    signup(anna, username="anna", email="anna@example.com")
    start_topic(anna)
    topic_id = app_module.get_db().execute("SELECT id FROM user_topics").fetchone()["id"]

    ben = client.application.test_client()
    signup(ben, username="ben", email="ben@example.com")
    start_topic(ben)

    anna.post(f"/api/continue-topic/{topic_id}")
    assert "Lesson for Anna" in lesson_page(anna)


def test_student_cannot_open_a_chapter_they_have_not_generated(client, fake_ai, outbox):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    assert client.get("/learn/2").headers["Location"].endswith("/chapters")
    assert client.get("/api/quiz-data/2").status_code == 404


def test_deleting_a_topic_removes_its_lessons(client, fake_ai, outbox):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    topic_id = app_module.get_db().execute("SELECT id FROM user_topics").fetchone()["id"]
    client.post(f"/api/delete-topic/{topic_id}")
    assert app_module.get_db().execute("SELECT COUNT(*) FROM chapters").fetchone()[0] == 0


def test_public_leaderboard_is_gone(client, outbox):
    signup(client, username="anna", email="anna@example.com")
    assert client.get("/api/leaderboard").status_code == 404
    assert client.post("/api/leaderboard", json={"name": "<img src=x onerror=alert(1)>"}).status_code == 404


def test_student_cannot_open_another_students_topic(client, fake_ai, outbox):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    annas_topic = app_module.get_db().execute("SELECT id FROM user_topics").fetchone()["id"]
    ben = client.application.test_client()
    signup(ben, username="ben", email="ben@example.com")
    assert ben.post(f"/api/continue-topic/{annas_topic}").status_code == 404
    ben.post(f"/api/delete-topic/{annas_topic}")
    assert app_module.get_db().execute("SELECT COUNT(*) FROM user_topics").fetchone()[0] == 1
