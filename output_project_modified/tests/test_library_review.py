"""Ready-made lessons: chapter import, drafts and review (no real AI calls)."""
import io
import json

import pytest

import library
from db import get_db, set_reviewer
from helpers import signup
from utils import ai_processor

CSV = ("class,subject,chapter,title,learning_outcomes\n"
       "7,Science,1,Nutrition in Plants,Explain photosynthesis; Name parts of a leaf\n"
       "7,Science,2,Heat,Measure temperature\n")
WORDS = " ".join(["leaf"] * 150)


def lesson(narration=WORDS, **extra):
    return {"narration_script": narration, "game_type": "true_false_blitz", "game_items": [],
            "quiz_questions": [{"question": "What do leaves make?", "options": ["Food", "Rocks"], "correct": 0,
                                "explanation": "Leaves make food."}], **extra}


@pytest.fixture
def fake_writer(monkeypatch):
    calls = []

    def fake(chapter, style, gender, emotion, profile, raw_text, game, preferred_language="en"):
        calls.append({"chapter": chapter, "profile": profile, "game": game})
        return library.clean_chapter(lesson(), game)
    monkeypatch.setattr(ai_processor, "process_chapter", fake)
    return calls


def reviewer(client):
    signup(client, role="teacher", age=35, username="reviewer", email="rev@school.in")
    assert set_reviewer("reviewer", True)
    return client


def upload(client, text=CSV):
    return client.post("/library/review", data={"chapters_csv": (io.BytesIO(text.encode("utf-8-sig")), "c.csv")},
                       content_type="multipart/form-data")


def chapter_id(no=1):
    return get_db().execute("SELECT id FROM library_chapters WHERE chapter_no = ?", (no,)).fetchone()[0]


def lesson_row(version="standard", no=1):
    return get_db().execute("SELECT * FROM library_lessons WHERE chapter_id = ? AND version = ?",
                            (chapter_id(no), version)).fetchone()


# --- who can review ---

def test_only_reviewers_can_open_the_review_pages(client, outbox):
    assert "/login" in client.get("/library/review").headers["Location"]
    signup(client, role="teacher", age=35, username="plain", email="plain@school.in")
    assert client.get("/library/review").status_code == 403
    assert b"Review lessons" not in client.get("/students").data
    assert set_reviewer("plain", True)
    assert client.get("/library/review").status_code == 200
    set_reviewer("plain", False)  # taking access away works straight away, without signing out
    assert client.get("/library/review").status_code == 403


def test_reviewer_link_shows_after_signing_in(client, outbox):
    reviewer(client)
    client.get("/logout")
    client.post("/login", data={"login_id": "reviewer", "password": "longpassword"})
    assert b"Review lessons" in client.get("/students").data


def test_students_cannot_be_made_reviewers(client, outbox):
    signup(client, username="anna", email="anna@example.com")
    assert set_reviewer("anna", True) is False
    assert set_reviewer("nobody", True) is False
    assert client.get("/library/review").status_code == 403


def test_review_pages_closed_in_student_mode(client, outbox):
    reviewer(client)
    client.post("/students/new", data={"name": "Aarav", "date_of_birth": "2014-01-01", "parent_email": "p@example.com"})
    with client.session_transaction() as s:
        s["locked"] = True
    assert client.get("/library/review").headers["Location"].endswith("/unlock")


# --- chapter list ---

def test_chapter_list_import_and_update(client, outbox):
    reviewer(client)
    assert upload(client).status_code == 302
    page = client.get("/library/review?class=7&subject=Science").get_data(as_text=True)
    assert "1. Nutrition in Plants" in page and "Not written yet" in page
    upload(client, "class,subject,chapter,title,learning_outcomes\n7,Science,2,Heat and Temperature,\n")
    titles = [r[0] for r in get_db().execute("SELECT title FROM library_chapters ORDER BY chapter_no")]
    assert titles == ["Nutrition in Plants", "Heat and Temperature"]


@pytest.mark.parametrize("text, message", [
    ("title,class\n", "The first line must be"),
    ("", "The first line must be"),
    ("class,subject,chapter,title\nseven,Science,1,X\n", "whole numbers"),
    ("class,subject,chapter,title\n5,Science,1,X\n", "between 6 and 10"),
    ("class,subject,chapter,title\n7,Science,0,X\n", "chapter must be between 1 and 50"),
    ("class,subject,chapter,title\n7,,1,X\n", "subject is missing"),
    ("class,subject,chapter,title\n7,Science,1,\n", "title is missing"),
    ("class,subject,chapter,title\n7,Science,1," + "x" * 201 + "\n", "longer than 200"),
])
def test_bad_chapter_lists_are_refused_whole(client, outbox, text, message):
    reviewer(client)
    good_then_bad = text if not text.startswith("class") else text + "7,Science,3,Fine row\n"
    response = upload(client, good_then_bad)
    assert response.status_code == 400 and message in response.get_data(as_text=True)
    assert get_db().execute("SELECT COUNT(*) FROM library_chapters").fetchone()[0] == 0


def test_upload_needs_a_utf8_file(client, outbox):
    reviewer(client)
    assert b"Choose a CSV file" in client.post("/library/review", data={}).data
    bad = client.post("/library/review", data={"chapters_csv": (io.BytesIO(b"\xff\xfe\x00bad"), "c.csv")},
                      content_type="multipart/form-data")
    assert b"CSV UTF-8" in bad.data


# --- drafts ---

def test_draft_is_written_for_the_right_student_type(client, outbox, fake_writer):
    reviewer(client)
    upload(client)
    client.post(f"/library/review/{chapter_id(2)}/calm/draft")
    call = fake_writer[0]
    assert call["profile"]["has_autism"] and call["profile"]["age_range"] == "11-13"
    assert call["game"] == "concept_connect"  # chapter 2 gets the second game type
    assert "Learning outcomes to cover: Measure temperature" in call["chapter"]["content_slice"]
    assert "Do not copy text from any textbook" in call["chapter"]["content_slice"]
    assert lesson_row("calm", 2)["status"] == "draft"


def test_failed_draft_keeps_the_old_lesson(client, outbox, fake_writer, monkeypatch):
    reviewer(client)
    upload(client)
    client.post(f"/library/review/{chapter_id()}/standard/draft")
    monkeypatch.setattr(ai_processor, "process_chapter", lambda *a, **k: (_ for _ in ()).throw(TimeoutError()))
    client.post(f"/library/review/{chapter_id()}/standard/draft")
    assert b"couldn&#39;t write a usable draft" in client.get("/library/review").data
    assert lesson_row()["status"] == "draft"


@pytest.mark.parametrize("path", ["/library/review/999/standard/draft", "/library/review/1/fancy/draft"])
def test_draft_for_unknown_chapter_or_version(client, outbox, path):
    reviewer(client)
    upload(client)
    assert client.post(path).status_code == 404


def test_age_band_by_class():
    assert [library.age_range_for_class(c) for c in (6, 8, 9, 10)] == ["11-13", "11-13", "14-16", "14-16"]


# --- reviewing ---

def review_form(**changes):
    form = {"narration_script": WORDS, "q0_question": "What do leaves make?", "q0_option0": "Food",
            "q0_option1": "Rocks", "q0_option2": "", "q0_option3": "", "q0_correct": "0",
            "q0_explanation": "Leaves make food.", "action": "approve"}
    form.update(changes)
    return form


@pytest.fixture
def draft(client, outbox, fake_writer):
    reviewer(client)
    upload(client)
    client.post(f"/library/review/{chapter_id()}/standard/draft")
    return lesson_row()["id"]


def test_review_page_shows_the_whole_lesson(client, draft):
    page = client.get(f"/library/lessons/{draft}").get_data(as_text=True)
    assert "Nutrition in Plants" in page and "Draft: students can't see this yet" in page
    assert "Explain photosynthesis" in page and "What do leaves make? Answer: Food (true)" in page


def test_approve_with_edits(client, draft):
    response = client.post(f"/library/lessons/{draft}", data=review_form(
        narration_script=WORDS + " corrected", q0_option2="Light", q0_correct="2",
        q1_question="Where is food made?", q1_option0="Roots", q1_option1="Leaves", q1_correct="1"))
    assert response.status_code == 302
    row = lesson_row()
    saved = json.loads(row["data_json"])
    assert row["status"] == "approved" and row["reviewed_by"] and row["reviewed_at"]
    assert saved["narration_script"].endswith("corrected")
    assert saved["quiz_questions"][0]["options"] == ["Food", "Rocks", "Light"]
    assert saved["quiz_questions"][0]["correct"] == 2 and saved["quiz_questions"][1]["correct"] == 1


def test_remove_a_question_and_save_as_draft(client, draft):
    client.post(f"/library/lessons/{draft}", data=review_form(
        q1_question="Extra?", q1_option0="Yes", q1_option1="No", q1_correct="0", action="save"))
    assert len(json.loads(lesson_row()["data_json"])["quiz_questions"]) == 2
    client.post(f"/library/lessons/{draft}", data=review_form(
        q1_question="Extra?", q1_option0="Yes", q1_option1="No", q1_correct="0", q1_remove="1", action="save"))
    row = lesson_row()
    assert row["status"] == "draft" and row["reviewed_by"] is None
    assert len(json.loads(row["data_json"])["quiz_questions"]) == 1


@pytest.mark.parametrize("changes, message", [
    ({"q0_correct": ""}, "choose which answer is correct"),
    ({"q0_correct": "3"}, "choose which answer is correct"),
    ({"q0_correct": "9"}, "choose which answer is correct"),
    ({"q0_option1": "Food"}, "at least two different answers"),
    ({"q0_option1": ""}, "at least two different answers"),
    ({"narration_script": "Too short."}, "too short"),
    ({"q0_question": ""}, "no usable quiz questions"),
])
def test_unusable_edits_are_explained_and_not_saved(client, draft, changes, message):
    response = client.post(f"/library/lessons/{draft}", data=review_form(**changes))
    assert response.status_code == 400 and message in response.get_data(as_text=True)
    assert lesson_row()["status"] == "draft"


def test_reject_needs_a_reason(client, draft):
    assert b"Say briefly what is wrong" in client.post(f"/library/lessons/{draft}", data={"action": "reject"}).data
    client.post(f"/library/lessons/{draft}", data={"action": "reject", "review_note": "Wrong fact about roots"})
    row = lesson_row()
    assert row["status"] == "rejected" and row["review_note"] == "Wrong fact about roots"
    assert b"Rejected: Wrong fact about roots" in client.get(f"/library/lessons/{draft}").data


def test_unknown_lesson_or_action(client, draft):
    assert client.get("/library/lessons/999").status_code == 404
    assert client.post(f"/library/lessons/{draft}", data={"action": "publish"}).status_code == 400


# --- terminal command ---

def test_terminal_command_writes_missing_drafts(client, outbox, fake_writer, capsys, monkeypatch):
    reviewer(client)
    upload(client)
    assert library._cli(["generate", "--class", "7", "--subject", "Science", "--version", "standard"]) is None
    assert len(fake_writer) == 2
    library._cli(["generate", "--class", "7", "--subject", "Science", "--version", "standard"])
    assert len(fake_writer) == 2  # nothing new to write
    library._cli(["generate", "--class", "7", "--subject", "Science", "--version", "standard", "--redo"])
    assert len(fake_writer) == 4
    monkeypatch.setattr(ai_processor, "process_chapter", lambda *a, **k: (_ for _ in ()).throw(TimeoutError()))
    library._cli(["generate", "--class", "7", "--subject", "Science", "--version", "calm"])
    assert "failed (TimeoutError), run again later" in capsys.readouterr().out
    assert "Import the chapter list first" in library._cli(["generate", "--class", "8", "--subject", "Maths"])
