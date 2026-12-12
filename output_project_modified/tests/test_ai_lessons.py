"""Lesson generation, quiz grading and the tutor, with the AI replaced by fakes (no real AI calls)."""
import json
import logging

import pytest
import requests

import app as app_module
from db import get_db
from helpers import signup, start_topic
from utils import ai_processor
from utils.lesson_checks import LessonInvalid

GOOD_QUIZ = [{"question": "What do leaves make?", "options": ["Food", "Rocks"], "correct": 0}]


def ai_reply(words, **extra):
    return json.dumps({"narration_script": " ".join(["leaf"] * words), "quiz_questions": GOOD_QUIZ,
                       "game_items": [], **extra})


@pytest.fixture
def scripted_ai(monkeypatch):
    """call_llm returns the queued replies in order (an exception in the queue is raised)."""
    replies, prompts = [], []

    def fake(system_prompt, user_prompt, model=None, long_reply=False):
        prompts.append((system_prompt, user_prompt))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
    monkeypatch.setattr(ai_processor, "call_llm", fake)
    monkeypatch.setattr(app_module, "call_llm", fake)
    return replies, prompts


def make_chapter(game="true_false_blitz"):
    return ai_processor.process_chapter({"id": 1, "title": "Leaves (plants)"}, "focus", "female", "okay", {}, "",
                                        game)


# --- generation ---

def test_unusable_answers_are_retried(scripted_ai):
    replies, prompts = scripted_ai
    replies += ["Sorry, I can't do that.", ai_reply(500)]
    chapter = make_chapter()
    assert len(prompts) == 2 and chapter["quiz_questions"][0]["options"] == ["Food", "Rocks"]


def test_all_answers_unusable_raises_a_clear_error(scripted_ai):
    """Regression: this path used to crash with NameError and then save placeholder questions."""
    replies, _ = scripted_ai
    replies += ["not json", "{}", ai_reply(5)]
    with pytest.raises(LessonInvalid, match="chapter"):
        make_chapter()


def test_thin_lesson_is_asked_for_again_and_the_longer_one_kept(scripted_ai):
    replies, prompts = scripted_ai
    replies += [ai_reply(150), ai_reply(600)]
    assert len(make_chapter()["narration_script"].split()) == 600 and len(prompts) == 2


@pytest.mark.parametrize("second", [ai_reply(120), "garbage", requests.exceptions.Timeout()])
def test_thin_lesson_is_kept_if_the_second_try_is_no_better(scripted_ai, second):
    replies, _ = scripted_ai
    replies += [ai_reply(150), second]
    assert len(make_chapter()["narration_script"].split()) == 150


def test_voice_speed_and_diagram_are_tidied(scripted_ai):
    replies, _ = scripted_ai
    replies.append(ai_reply(500, narrator_voice="Use en-GB-SoniaNeural please", tts_rate="slow",
                            tts_pitch="-2Hz", key_concepts=["Light (sun)", "Water"], visualization="nope"))
    chapter = make_chapter()
    assert (chapter["narrator_voice"], chapter["tts_rate"], chapter["tts_pitch"]) == ("en-GB-SoniaNeural", "+0%", "-2Hz")
    assert chapter["visualization"]["mermaid_code"] == "mindmap\n  root((Leaves plants))\n    Light sun\n    Water"


def test_good_diagram_is_kept(scripted_ai):
    replies, _ = scripted_ai
    code = "mindmap\n  root((Leaves))\n    Light"
    replies.append(ai_reply(500, narrator_voice="robot", visualization={"title": "Leaf map", "mermaid_code": code}))
    chapter = make_chapter()
    assert chapter["visualization"] == {"type": "mindmap", "title": "Leaf map", "mermaid_code": code}
    assert chapter["narrator_voice"] == "en-US-AriaNeural"


def test_syllabus_without_chapters_is_rejected_not_faked(scripted_ai):
    replies, _ = scripted_ai
    replies += ['{"chapters": []}', "```json\n{\"topic_title\": \"x\"}\n```"]
    with pytest.raises(LessonInvalid, match="syllabus"):
        ai_processor.generate_syllabus("Plants make food.")


def test_good_syllabus(scripted_ai):
    replies, _ = scripted_ai
    replies.append(json.dumps({"topic_title": "Plants", "chapters": [{"id": "one", "title": "Leaves"}]}))
    assert ai_processor.generate_syllabus("Plants make food.")["chapters"][0]["id"] == 1


# --- routes ---

def test_failed_topic_start_shows_a_plain_message_and_saves_nothing(client, outbox, monkeypatch, caplog):
    signup(client, username="anna", email="anna@example.com")

    def fail(text, preferred_language="en"):
        raise LessonInvalid("syllabus: no usable chapters")
    monkeypatch.setattr(app_module, "generate_syllabus", fail)
    client.post("/upload", data={"content_type": "text", "text_input": "My address is 12 Secret Lane."})
    response = client.post("/api/init-pipeline")
    assert response.status_code == 502
    assert response.get_json()["error"] == app_module.LESSON_FAILED
    assert get_db().execute("SELECT COUNT(*) FROM user_topics").fetchone()[0] == 0
    assert "Secret Lane" not in caplog.text


def test_failed_chapter_is_not_saved_and_can_be_retried(client, fake_ai, outbox, monkeypatch):
    signup(client, username="anna", email="anna@example.com")
    good_chapter = app_module.process_chapter

    def network_down(*args, **kwargs):
        raise requests.exceptions.ConnectionError("https://api.example/secret-detail")
    monkeypatch.setattr(app_module, "process_chapter", network_down)
    client.post("/upload", data={"content_type": "text", "text_input": "Plants."})
    client.post("/onboarding", json={"style": "focus"})
    client.post("/api/init-pipeline")
    response = client.post("/api/generate-chapter/1")
    assert response.status_code == 502 and "secret-detail" not in response.get_data(as_text=True)
    assert get_db().execute("SELECT COUNT(*) FROM chapters").fetchone()[0] == 0

    monkeypatch.setattr(app_module, "process_chapter", good_chapter)
    assert client.post("/api/generate-chapter/1").get_json()["status"] == "success"


# --- quiz grading (regression: the browser used to send its own score) ---

def progress(client, chapter="1"):
    with client.session_transaction() as s:
        return s["chapter_progress"][chapter], s.get("total_xp", 0)


def test_quiz_is_graded_on_the_server(client, fake_ai, outbox):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    reply = client.post("/api/submit-quiz", json={"chapter_id": 1, "answers": [0, 0], "score": 100}).get_json()
    assert reply["score"] == 50 and reply["redirect"].endswith("/results/1")
    saved = json.loads(get_db().execute("SELECT chapter_progress_json FROM user_topics").fetchone()[0])
    assert saved["1"]["quiz_score"] == 50 and saved["1"]["completed"]


def test_retaking_a_quiz_only_adds_xp_for_a_better_result(client, fake_ai, outbox):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    client.post("/api/submit-quiz", json={"chapter_id": 1, "answers": [0, 0]})   # 50% -> 250 XP
    assert progress(client)[1] == 250
    client.post("/api/submit-quiz", json={"chapter_id": 1, "answers": [0, 0]})   # same again: nothing more
    assert progress(client)[1] == 250
    client.post("/api/submit-quiz", json={"chapter_id": 1, "answers": [0, 1]})   # 100% -> 350 XP in total
    chapter, total = progress(client)
    assert total == 350 and chapter["quiz_score"] == 100
    client.post("/api/submit-quiz", json={"chapter_id": 1, "answers": []})       # worse: score recorded, XP kept
    chapter, total = progress(client)
    assert total == 350 and chapter["quiz_score"] == 0 and chapter["xp_earned"] == 350


@pytest.mark.parametrize("body", [{"chapter_id": 2, "answers": [0]}, {"chapter_id": "x"}, {}, None])
def test_quiz_for_a_missing_lesson(client, fake_ai, outbox, body):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    response = client.post("/api/submit-quiz", json=body) if body is not None else client.post("/api/submit-quiz")
    assert response.status_code == 404


def test_quiz_data_drops_broken_questions(client, outbox, monkeypatch):
    signup(client, username="anna", email="anna@example.com")
    monkeypatch.setattr(app_module, "generate_syllabus", lambda text, preferred_language="en": {
        "topic_title": "Plants", "chapters": [{"id": 1, "title": "Leaves"}]})
    monkeypatch.setattr(app_module, "process_chapter", lambda *a, **k: {
        "narration_script": "x", "quiz_questions": [GOOD_QUIZ[0], {"question": "Broken", "options": [], "correct": 9}]})
    start_topic(client)
    assert [q["question"] for q in client.get("/api/quiz-data/1").get_json()["questions"]] == ["What do leaves make?"]


# --- tutor ---

def test_tutor_has_safety_rules_and_treats_the_question_as_material(client, fake_ai, outbox, scripted_ai, caplog):
    replies, prompts = scripted_ai
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    replies.append('  "Leaves make food from light."  ')
    caplog.set_level(logging.DEBUG)
    reply = client.post("/api/ask-tutor", json={"question": "I live at 12 Secret Lane. What do leaves make?",
                                                "chapter_id": 1}).get_json()
    assert reply == {"success": True, "answer": "Leaves make food from light."}
    system_prompt, user_prompt = prompts[0]
    assert "talk to a parent, teacher or another adult they trust" in system_prompt
    assert "<lesson>\nLesson for Anna\n</lesson>" in system_prompt
    assert user_prompt.startswith("<question>") and "Secret Lane" not in caplog.text


@pytest.mark.parametrize("question, message", [("", "Type a question first."), ("   ", "Type a question first."),
                                               (None, "Type a question first."), (42, "Type a question first."),
                                               ("x" * 301, "under 300 characters")])
def test_tutor_rejects_empty_or_long_questions(client, fake_ai, outbox, question, message):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    response = client.post("/api/ask-tutor", json={"question": question, "chapter_id": 1})
    assert response.status_code == 400 and message in response.get_json()["error"]


def test_tutor_failure_is_explained_without_logging_the_question(client, fake_ai, outbox, scripted_ai, caplog):
    replies, _ = scripted_ai
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    replies.append(requests.exceptions.Timeout("slow"))
    response = client.post("/api/ask-tutor", json={"question": "My phone is 98765 43210", "chapter_id": 1})
    assert response.status_code == 502 and "try again in a minute" in response.get_json()["error"]
    assert "98765" not in caplog.text


# --- quiz timer: on for students without learning needs, off for those with them ---

@pytest.mark.parametrize("profile, timed", [
    (None, True), ({}, True), ({"has_dyslexia": False, "confidence_level": "low"}, True),
    ({"has_adhd": True}, False), ({"has_anxiety": True}, False), ({"slow_processing": True}, False),
    ({"sensory_sensitive": True}, False), ({"working_memory": True}, False),
])
def test_which_students_get_a_timer(profile, timed):
    assert app_module.quiz_is_timed(profile) is timed


def test_self_signed_up_student_has_a_timed_quiz(client, fake_ai, outbox):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    page = client.get("/quiz/1").get_data(as_text=True)
    assert "window.quizTimed = true;" in page and 'role="timer"' in page


def test_student_with_learning_needs_has_no_timer(client, fake_ai, outbox):
    from helpers import dob_for_age, learner_row
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    client.post("/students/new", data={"name": "Kabir", "date_of_birth": dob_for_age(9), "confirm_guardian": "yes"})
    kabir = learner_row(name="Kabir")
    client.post("/parent-form", data={"learner_id": kabir["id"], "needs": ["anxiety_tests"]})
    client.post("/pin", data={"pin": "2468", "confirm_pin": "2468", "learner_id": kabir["id"]})
    start_topic(client)
    page = client.get("/quiz/1").get_data(as_text=True)
    assert "window.quizTimed = false;" in page and 'role="timer"' not in page
