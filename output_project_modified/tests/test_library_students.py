"""Students using ready-made lessons: only approved ones, in the version that suits them."""
import json

import pytest

import app as app_module
import library
from db import get_db
from helpers import dob_for_age, learner_row, signup

WORDS = " ".join(["leaf"] * 150)


def lesson(text):
    return library.clean_chapter({"narration_script": f"{text} {WORDS}", "game_items": [], "quiz_questions": [
        {"question": "What do leaves make?", "options": ["Food", "Rocks"], "correct": 0}]}, "true_false_blitz")


def add_chapters(rows="7,Science,1,Nutrition in Plants,Photosynthesis; Leaves\n7,Science,2,Heat,\n"):
    saved, errors = library.import_chapters("class,subject,chapter,title,learning_outcomes\n" + rows)
    assert not errors
    return {r["chapter_no"]: r["id"] for r in get_db().execute("SELECT * FROM library_chapters")}


def publish(chapter_id, version, text, status="approved"):
    library._save_lesson(chapter_id, version, lesson(text), status, reviewer=None, note=None)


@pytest.fixture
def no_ai(monkeypatch):
    """Ready-made lessons must never call the AI."""
    def fail(*args, **kwargs):
        raise AssertionError("the AI was called")
    monkeypatch.setattr(app_module, "process_chapter", fail)


def open_chapter(client, chapter=1):
    return client.post(f"/api/generate-chapter/{chapter}")


def start(client, class_level=7, subject="Science"):
    return client.post("/lessons/start", data={"class_level": class_level, "subject": subject})


# --- picking a version ---

@pytest.mark.parametrize("profile, version", [
    (None, "standard"), ({}, "standard"), ({"confidence_level": "low"}, "standard"),
    ({"has_dyslexia": True}, "simplified"), ({"has_adhd": True}, "simplified"), ({"slow_processing": True}, "simplified"),
    ({"has_autism": True}, "calm"), ({"has_anxiety": True}, "calm"), ({"sensory_sensitive": True}, "calm"),
    ({"has_autism": True, "has_dyslexia": True}, "calm"),
])
def test_version_for_profile(profile, version):
    assert library.version_for(profile) == version


@pytest.mark.parametrize("approved, profile, expected", [
    (["standard", "calm"], {"has_anxiety": True}, "calm"),
    (["standard", "simplified"], {"has_anxiety": True}, "standard"),   # their version isn't approved yet
    (["simplified"], {}, "simplified"),                                 # only one version approved
    ([], {}, None),
])
def test_best_approved_version(client, approved, profile, expected):
    chapter_id = add_chapters()[1]
    for version in library.VERSIONS:
        publish(chapter_id, version, version, "approved" if version in approved else "draft")
    row = library.approved_lesson(chapter_id, profile)
    assert (row["version"] if row else None) == expected


# --- browsing ---

def test_only_subjects_with_approved_lessons_are_listed(client, outbox):
    add_chapters("7,Science,1,Plants,\n7,Science,2,Heat,\n8,Maths,1,Rational Numbers,\n")
    by_title = {r["title"]: r["id"] for r in get_db().execute("SELECT * FROM library_chapters")}
    publish(by_title["Plants"], "standard", "Plants")
    publish(by_title["Heat"], "standard", "Heat", status="draft")
    signup(client, username="anna", email="anna@example.com")
    page = client.get("/lessons").get_data(as_text=True)
    assert "Start Class 7 Science" in page and "1 chapter ready" in page and "Maths" not in page


def test_empty_library_offers_upload_instead(client, outbox):
    signup(client, username="anna", email="anna@example.com")
    assert b"No ready-made lessons yet" in client.get("/lessons").data
    assert b"Ready-made lessons" in client.get("/dashboard").data


def test_signed_out_visitors_are_sent_to_sign_in(client):
    assert "/login" in client.get("/lessons").headers["Location"]
    assert "/login" in start(client).headers["Location"]


# --- learning ---

def test_student_gets_the_approved_lesson_without_any_ai_call(client, outbox, no_ai):
    ids = add_chapters()
    publish(ids[1], "standard", "Standard plants lesson")
    publish(ids[2], "standard", "Heat draft", status="draft")
    signup(client, username="anna", email="anna@example.com")
    assert start(client).headers["Location"].endswith("/chapters")

    chapters_page = client.get("/chapters").get_data(as_text=True)
    assert "Nutrition in Plants" in chapters_page and "Heat" not in chapters_page
    assert open_chapter(client).get_json()["status"] == "success"
    assert "Standard plants lesson" in client.get("/learn/1").get_data(as_text=True)
    assert open_chapter(client, 2).status_code == 404   # draft chapters are not in the list


def test_student_with_anxiety_gets_the_calm_version(client, outbox, no_ai):
    ids = add_chapters()
    publish(ids[1], "standard", "Standard plants lesson")
    publish(ids[1], "calm", "Calm plants lesson")
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    client.post("/students/new", data={"name": "Kabir", "date_of_birth": dob_for_age(12), "confirm_guardian": "yes"})
    kabir = learner_row(name="Kabir")
    client.post("/parent-form", data={"learner_id": kabir["id"], "needs": ["anxiety_overwhelm"]})
    client.post("/pin", data={"pin": "2468", "confirm_pin": "2468", "learner_id": kabir["id"]})
    start(client)
    open_chapter(client)
    assert "Calm plants lesson" in client.get("/learn/1").get_data(as_text=True)


def test_subject_with_no_approved_lessons_cannot_be_started(client, outbox):
    ids = add_chapters()
    publish(ids[1], "standard", "Draft", status="draft")
    signup(client, username="anna", email="anna@example.com")
    assert start(client).headers["Location"].endswith("/lessons")
    assert b"aren&#39;t available yet" in client.get("/lessons").data
    assert start(client, class_level="x").headers["Location"].endswith("/lessons")
    assert get_db().execute("SELECT COUNT(*) FROM user_topics").fetchone()[0] == 0


def test_starting_again_continues_and_adds_newly_approved_chapters(client, outbox, no_ai):
    ids = add_chapters()
    publish(ids[1], "standard", "Plants")
    signup(client, username="anna", email="anna@example.com")
    start(client)
    open_chapter(client)
    client.post("/api/submit-quiz", json={"chapter_id": 1, "answers": [0]})
    publish(ids[2], "standard", "Heat lesson")
    start(client)
    topics = get_db().execute("SELECT * FROM user_topics").fetchall()
    assert len(topics) == 1
    assert [c["title"] for c in json.loads(topics[0]["syllabus_json"])["chapters"]] == ["Nutrition in Plants", "Heat"]
    with client.session_transaction() as s:
        assert s["chapter_progress"]["1"]["completed"]   # progress kept
    open_chapter(client, 2)
    assert "Heat lesson" in client.get("/learn/2").get_data(as_text=True)


def test_reviewer_corrections_reach_students(client, outbox, no_ai):
    ids = add_chapters()
    publish(ids[1], "standard", "Leaves are blue")
    signup(client, username="anna", email="anna@example.com")
    start(client)
    open_chapter(client)
    assert "Leaves are blue" in client.get("/learn/1").get_data(as_text=True)
    publish(ids[1], "standard", "Leaves are green")   # reviewer fixes the fact
    open_chapter(client)
    assert "Leaves are green" in client.get("/learn/1").get_data(as_text=True)


def test_rejected_lesson_is_withdrawn_from_students(client, outbox, no_ai):
    ids = add_chapters()
    publish(ids[1], "standard", "Plants")
    signup(client, username="anna", email="anna@example.com")
    start(client)
    open_chapter(client)
    publish(ids[1], "standard", "Plants", status="rejected")
    response = open_chapter(client)
    assert response.status_code == 404 and "isn't ready yet" in response.get_json()["error"]
    assert client.get("/learn/1").headers["Location"].endswith("/chapters")


def test_ready_made_topic_follows_the_current_profile(client, outbox, no_ai):
    ids = add_chapters()
    publish(ids[1], "standard", "Standard lesson")
    publish(ids[1], "simplified", "Simplified lesson")
    signup(client, username="anna", email="anna@example.com")
    start(client)
    topic_id = get_db().execute("SELECT id FROM user_topics").fetchone()[0]
    with client.session_transaction() as s:
        s["learning_profile"] = {"has_dyslexia": True}
    client.post(f"/api/continue-topic/{topic_id}")
    open_chapter(client)
    assert "Simplified lesson" in client.get("/learn/1").get_data(as_text=True)
