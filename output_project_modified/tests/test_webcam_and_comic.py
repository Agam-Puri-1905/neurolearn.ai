"""Webcam safeguards, lesson view changes, and comics with pictures drawn in the background."""
import json

import pytest

import app as app_module
import reports
from db import get_db
from helpers import dob_for_age, learner_row, signup, start_topic
from utils.lesson_checks import LessonInvalid
from utils.story_generator import clean_story

PANELS = [{"dialogue": f"Leaves catch light, part {n}.", "scene_description": f"scene {n}", "sfx": "", "concept_taught": "light"}
          for n in range(6)]


def student(client, camera=True):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    with client.session_transaction() as s:
        s["camera_allowed"] = camera
    return get_db().execute("SELECT id FROM learners").fetchone()[0]


def log(client, **body):
    return client.post("/api/emotion-log", json={"emotion_state": "focused", "chapter_id": 1, **body})


# --- mood readings ---

def test_readings_need_parent_permission(client, fake_ai, outbox):
    student(client, camera=False)
    assert log(client).status_code == 403
    assert get_db().execute("SELECT COUNT(*) FROM emotion_logs").fetchone()[0] == 0


@pytest.mark.parametrize("state", ["happy", None, "<script>", 5, "switched_comic"])
def test_only_known_readings_are_stored(client, fake_ai, outbox, state):
    student(client)
    assert log(client, emotion_state=state).status_code == 400


@pytest.mark.parametrize("confidence, chapter, stored", [
    (0.7, 1, (0.7, 1)), (5, "1", (1.0, 1)), (-2, "x", (0.0, None)), ("high", None, (0.0, None)),
])
def test_reading_values_are_cleaned(client, fake_ai, outbox, confidence, chapter, stored):
    student(client)
    assert log(client, confidence=confidence, chapter_id=chapter).status_code == 200
    row = get_db().execute("SELECT confidence, chapter_id FROM emotion_logs").fetchone()
    assert (row["confidence"], row["chapter_id"]) == stored


def test_old_readings_are_deleted(client, fake_ai, outbox):
    learner_id = student(client)
    db = get_db()
    db.execute("INSERT INTO emotion_logs (learner_id, emotion_state, timestamp) VALUES (?, 'bored', datetime('now', '-31 days'))",
               (learner_id,))
    db.execute("INSERT INTO emotion_logs (learner_id, emotion_state, timestamp) VALUES (?, 'bored', datetime('now', '-29 days'))",
               (learner_id,))
    db.execute("INSERT INTO emotion_logs (learner_id, emotion_state, timestamp) VALUES (999, 'bored', datetime('now', '-31 days'))")
    db.commit()
    log(client)
    rows = get_db().execute("SELECT learner_id FROM emotion_logs ORDER BY id").fetchall()
    assert [r[0] for r in rows] == [learner_id, 999, learner_id]  # this student's old reading is gone


def test_webcam_no_longer_triggers_a_hidden_ai_rewrite(client, fake_ai, outbox):
    student(client)
    assert client.post("/api/emotion-intervention", json={"state": "anxious", "chapter_id": 1}).status_code == 404


# --- report ---

def test_report_separates_moods_from_view_changes(client, fake_ai, outbox):
    learner_id = student(client)
    for state in ["focused", "focused", "anxious", "switched_story", "switched_simple", "went_back"]:
        log(client, emotion_state=state)
    report = reports.build_report(learner_id)
    assert report["moods"] == [{"state": "focused", "percent": 67}, {"state": "anxious", "percent": 33}]
    assert (report["view_changes"], report["went_back"]) == (2, 1)


def test_parent_report_explains_view_changes(client, outbox):
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    client.post("/students/new", data={"name": "Kabir", "date_of_birth": dob_for_age(10), "confirm_guardian": "yes"})
    kabir = learner_row(name="Kabir")
    db = get_db()
    db.executemany("INSERT INTO emotion_logs (learner_id, emotion_state) VALUES (?, ?)",
                   [(kabir["id"], "switched_story"), (kabir["id"], "went_back")])
    db.commit()
    page = client.get(f"/students/{kabir['id']}/report").get_data(as_text=True)
    assert "switched to a comic or simpler view 1 time." in page and "Kabir chose to go back 1 time." in page


# --- lesson page ---

def test_face_reading_script_only_loads_with_permission(client, fake_ai, outbox):
    student(client, camera=False)
    page = client.get("/learn/1").get_data(as_text=True)
    assert "face-api" not in page and "window.cameraAllowed = false;" in page
    with client.session_transaction() as s:
        s["camera_allowed"] = True
    assert "face-api.min.js" in client.get("/learn/1").get_data(as_text=True)


@pytest.mark.parametrize("profile, ask", [({}, "false"), ({"has_autism": True}, "true"), ({"autism_routine": True}, "true"),
                                          ({"has_anxiety": True}, "false")])
def test_autistic_students_are_asked_before_the_view_changes(client, fake_ai, outbox, profile, ask):
    student(client)
    with client.session_transaction() as s:
        s["learning_profile"] = {**s["learning_profile"], **profile}
    assert f"window.askBeforeSwitch = {ask};" in client.get("/learn/1").get_data(as_text=True)


# --- comic text ---

def test_clean_story_keeps_usable_panels():
    story = clean_story({"story_title": " Light ", "panels": [PANELS[0], {"dialogue": ""}, "junk", *PANELS[1:], *PANELS],
                         "read_aloud_script": None})
    assert story["story_title"] == "Light" and len(story["panels"]) == 8
    assert [p["panel_number"] for p in story["panels"]] == list(range(1, 9))
    assert story["panels"][6]["panel_size"] == "large"
    assert story["read_aloud_script"].startswith("Leaves catch light, part 0.")


@pytest.mark.parametrize("bad", [None, {}, {"panels": PANELS[:3]}, {"panels": "six"}])
def test_story_that_teaches_nothing_is_rejected(bad):
    with pytest.raises(LessonInvalid):
        clean_story(bad)


@pytest.fixture
def comic(monkeypatch):
    calls = []

    def fake(content, title, concepts=None, calm=False):
        calls.append(calm)
        return clean_story({"story_title": "Light", "panels": PANELS})
    monkeypatch.setattr(app_module, "generate_manga_story", fake)
    monkeypatch.delenv("HUGGINGFACE_API_KEY", raising=False)
    return calls


def test_comic_text_comes_back_at_once_and_is_kept(client, fake_ai, outbox, comic):
    student(client)
    first = client.post("/api/generate-story", json={"chapter_id": 1}).get_json()
    assert first["pictures"] == "off" and len(first["panels"]) == 6
    assert all("image_data" not in p for p in first["panels"])
    client.post("/api/generate-story", json={"chapter_id": 1})
    assert comic == [False]  # second time comes from the saved copy


def test_comic_is_calm_for_anxious_students(client, fake_ai, outbox, comic):
    student(client)
    with client.session_transaction() as s:
        s["learning_profile"] = {"has_anxiety": True}
    client.post("/api/generate-story", json={"chapter_id": 1})
    assert comic == [True]


def test_comic_failure_is_explained_and_not_saved(client, fake_ai, outbox, monkeypatch):
    student(client)

    def fail(*args, **kwargs):
        raise LessonInvalid("comic has too few usable panels")
    monkeypatch.setattr(app_module, "generate_manga_story", fail)
    response = client.post("/api/generate-story", json={"chapter_id": 1})
    assert response.status_code == 502 and "keep going with the lesson" in response.get_json()["error"]
    saved = json.loads(get_db().execute("SELECT data_json FROM chapters").fetchone()[0])
    assert "story_data" not in saved


def test_comic_for_a_missing_chapter(client, fake_ai, outbox):
    student(client)
    assert client.post("/api/generate-story", json={"chapter_id": 9}).status_code == 404
    assert client.post("/api/generate-story").status_code == 404
    assert client.get("/api/story-pictures/1").status_code == 404   # no comic yet


# --- pictures drawn in the background ---

@pytest.fixture
def painter(monkeypatch):
    """Draws pictures straight away instead of in a background thread, so the test can check the result."""
    monkeypatch.setenv("HUGGINGFACE_API_KEY", "test-key")
    pictures = {}
    monkeypatch.setattr(app_module, "generate_manga_image", lambda scene, n: pictures.get(n, "QUJD"))

    class Inline:
        def __init__(self, target, args, daemon):
            self.target, self.args = target, args

        def start(self):
            self.target(*self.args)
    monkeypatch.setattr(app_module.threading, "Thread", Inline)
    return pictures


def test_pictures_arrive_separately(client, fake_ai, outbox, comic, painter, monkeypatch):
    monkeypatch.setenv("HUGGINGFACE_API_KEY", "test-key")
    painter[2] = None  # one picture fails
    student(client)
    reply = client.post("/api/generate-story", json={"chapter_id": 1}).get_json()
    assert reply["pictures"] == "on" and all("image_data" not in p for p in reply["panels"])

    pictures = client.get("/api/story-pictures/1").get_json()
    assert pictures["done"] is True
    assert set(pictures["pictures"]) == {"0", "2", "3", "4", "5"}
    assert set(client.get("/api/story-pictures/1?have=0,2,x").get_json()["pictures"]) == {"3", "4", "5"}


def test_no_second_drawing_job_for_the_same_comic(client, fake_ai, outbox, comic, monkeypatch):
    monkeypatch.setenv("HUGGINGFACE_API_KEY", "test-key")
    started = []

    class Recorder:
        def __init__(self, target, args, daemon):
            started.append(args)

        def start(self):
            pass
    monkeypatch.setattr(app_module.threading, "Thread", Recorder)
    student(client)
    client.post("/api/generate-story", json={"chapter_id": 1})
    client.post("/api/generate-story", json={"chapter_id": 1})
    assert len(started) == 1
    assert client.get("/api/story-pictures/1").get_json()["done"] is False   # still drawing
    app_module._drawing.clear()


def test_drawing_stops_if_the_lesson_is_deleted(client, fake_ai, outbox, comic, painter):
    student(client)
    topic_id = get_db().execute("SELECT id FROM user_topics").fetchone()[0]
    client.post("/api/delete-topic/" + str(topic_id))
    app_module._draw_story_images(topic_id, 1)   # nothing to draw, no error
    assert (topic_id, 1) not in app_module._drawing
