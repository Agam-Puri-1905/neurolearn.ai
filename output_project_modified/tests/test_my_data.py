"""Downloading and deleting data, and the privacy notice."""
import json

import pytest

from db import get_db
from helpers import dob_for_age, learner_row, signup, start_topic


def count(sql, *args):
    return get_db().execute(sql, args).fetchone()[0]


@pytest.fixture
def teacher_with_kabir(client, outbox, fake_ai):
    """A teacher, a student Kabir with a profile, a lesson, a quiz result, a mood reading and a report."""
    signup(client, role="teacher", age=35, username="tara", email="tara@example.com")
    client.post("/students/new", data={"name": "Kabir", "date_of_birth": dob_for_age(10),
                                       "parent_email": "dad@example.com", "confirm_guardian": "yes"})
    kabir = learner_row(name="Kabir")
    db = get_db()
    db.execute("UPDATE learners SET consent_status = 'approved', camera_allowed = 1, profile_json = ? WHERE id = ?",
               (json.dumps({"has_adhd": True}), kabir["id"]))
    db.commit()
    client.post("/pin", data={"pin": "2468", "confirm_pin": "2468", "learner_id": kabir["id"]})
    client.post(f"/students/{kabir['id']}/start")                      # student mode, as in class
    start_topic(client)
    client.post("/api/submit-quiz", json={"chapter_id": 1, "answers": [0, 1]})
    db.execute("INSERT INTO emotion_logs (user_id, learner_id, emotion_state) VALUES (?, ?, 'focused')",
               (kabir["guardian_id"], kabir["id"]))
    db.execute("INSERT INTO reports (learner_id, shared_by, sent_to, data_json) VALUES (?, ?, 'dad@example.com', '{}')",
               (kabir["id"], kabir["guardian_id"]))
    db.commit()
    client.post("/unlock", data={"pin": "2468"})                           # back to the teacher
    return client, learner_row(name="Kabir")


def test_teacher_downloads_everything_about_a_student(teacher_with_kabir):
    client, kabir = teacher_with_kabir
    reply = client.get(f"/students/{kabir['id']}/data")
    assert reply.status_code == 200 and "attachment" in reply.headers["Content-Disposition"]
    assert reply.headers["Cache-Control"] == "no-store"
    data = reply.get_json()
    assert data["student"]["name"] == "Kabir" and data["learning_profile"] == {"has_adhd": True}
    assert data["topics"][0]["uploaded_material"] == "Plants make food from light."
    assert data["topics"][0]["progress"]["1"]["quiz_score"] == 100 and data["topics"][0]["lessons"]
    assert data["webcam_mood_readings"][0]["emotion_state"] == "focused" and len(data["reports_shared"]) == 1
    assert "password" not in reply.get_data(as_text=True) and "pin_hash" not in reply.get_data(as_text=True)


def test_delete_needs_the_name_typed(teacher_with_kabir):
    client, kabir = teacher_with_kabir
    assert "Type <strong>Kabir</strong>" in client.get(f"/students/{kabir['id']}/delete").get_data(as_text=True)
    reply = client.post(f"/students/{kabir['id']}/delete", data={"confirm_name": "Kab"})
    assert reply.status_code == 400 and learner_row(name="Kabir")


def test_deleting_a_student_removes_all_their_data(teacher_with_kabir):
    client, kabir = teacher_with_kabir
    reply = client.post(f"/students/{kabir['id']}/delete", data={"confirm_name": " kabir "})
    assert reply.status_code == 302
    assert learner_row(name="Kabir") is None
    for table in ("user_topics", "emotion_logs", "reports"):
        assert count(f"SELECT COUNT(*) FROM {table} WHERE learner_id = ?", kabir["id"]) == 0
    assert count("SELECT COUNT(*) FROM chapters") == 0
    assert count("SELECT COUNT(*) FROM users WHERE username = 'tara'") == 1      # the teacher stays
    assert "Kabir and all their learning data have been deleted" in client.get("/students").get_data(as_text=True)


def test_other_adults_cannot_download_or_delete(teacher_with_kabir, outbox):
    client, kabir = teacher_with_kabir
    client.get("/logout")
    signup(client, role="parent", age=40, username="other", email="other@example.com")
    assert client.get(f"/students/{kabir['id']}/data").status_code == 404
    assert client.post(f"/students/{kabir['id']}/delete", data={"confirm_name": "Kabir"}).status_code == 404
    assert learner_row(name="Kabir")


def test_not_available_in_student_mode(teacher_with_kabir):
    client, kabir = teacher_with_kabir
    with client.session_transaction() as s:
        s["locked"] = True
    assert client.get(f"/students/{kabir['id']}/data").status_code == 302
    assert client.get("/account").status_code == 302 and client.get("/account/data").status_code == 404


def test_adult_must_delete_students_before_their_account(teacher_with_kabir):
    client, kabir = teacher_with_kabir
    page = client.get("/account").get_data(as_text=True)
    assert "You still manage 1 student" in page
    reply = client.post("/account/delete", data={"confirm": "DELETE", "password": "longpassword"})
    assert reply.status_code == 400 and count("SELECT COUNT(*) FROM users WHERE username = 'tara'") == 1
    client.post(f"/students/{kabir['id']}/delete", data={"confirm_name": "Kabir"})
    reply = client.post("/account/delete", data={"confirm": "DELETE", "password": "longpassword"})
    assert reply.status_code == 302 and count("SELECT COUNT(*) FROM users") == 0
    assert client.get("/students").status_code == 302                          # signed out


@pytest.mark.parametrize("form", [{"confirm": "delete", "password": "longpassword"},
                                  {"confirm": "DELETE", "password": "wrong-password"}, {}])
def test_account_delete_needs_word_and_password(client, outbox, form):
    signup(client, username="riya", email="riya@example.com")
    assert client.post("/account/delete", data=form).status_code == 400
    assert count("SELECT COUNT(*) FROM users") == 1


def test_student_deletes_own_account_and_learning(client, outbox, fake_ai):
    signup(client, username="riya", email="riya@example.com")      # an adult student, no consent needed
    start_topic(client)
    data = client.get("/account/data").get_json()
    assert data["account"]["username"] == "riya" and data["topics"]
    reply = client.post("/account/delete", data={"confirm": "DELETE", "password": "longpassword"})
    assert reply.status_code == 302
    for table in ("users", "learners", "user_topics", "chapters"):
        assert count(f"SELECT COUNT(*) FROM {table}") == 0


def test_consent_link_for_a_deleted_student_fails_gracefully(client, outbox):
    signup(client, username="minor", email="minor@example.com", age=12, parent_email="mum@example.com")
    link = next(m for m in outbox if m["to"] == "mum@example.com")
    from helpers import consent_path
    path = consent_path(link)
    client.post("/account/delete", data={"confirm": "DELETE", "password": "longpassword"})
    client.get("/logout")
    assert client.get(path).status_code == 404


def test_privacy_notice_is_public_and_linked(client):
    page = client.get("/privacy").get_data(as_text=True)
    assert page.count("<h1") == 1 and "Draft." in page and "Groq" in page and "Data Protection Board" in page
    assert "deleted after 30 days" in page.lower() and "within 14 days" in page
    assert 'href="/privacy"' in client.get("/").get_data(as_text=True)
    assert 'href="/privacy"' in client.get("/signup").get_data(as_text=True)


def test_privacy_notice_shows_the_contact_email_when_set(client, monkeypatch):
    monkeypatch.setenv("SUPPORT_EMAIL", "help@example.org")
    assert "mailto:help@example.org" in client.get("/privacy").get_data(as_text=True)
    monkeypatch.delenv("SUPPORT_EMAIL")
    assert "Contact details will be added" in client.get("/privacy").get_data(as_text=True)
