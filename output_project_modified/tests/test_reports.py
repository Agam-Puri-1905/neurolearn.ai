"""Progress reports and sharing them with parents."""
import json

import pytest

import reports
from db import get_db
from helpers import consent_path, dob_for_age, learner_row, signup


def teacher_and_approved_student(client, outbox):
    signup(client, role="teacher", age=35, username="msiyer", email="iyer@school.in")
    client.post("/students/new", data={"name": "Aarav", "date_of_birth": dob_for_age(11),
                                       "parent_email": "aarav.parent@example.com"})
    client.application.test_client().post(consent_path(outbox[-1]), data={
        "decision": "approve", "guardian_name": "Parent", "confirm_guardian": "yes"})
    return learner_row(name="Aarav")


def add_progress(learner_id):
    """Two topics: one with quiz scores 80 and 60 (1 of 3 chapters unfinished), one untouched."""
    db = get_db()
    syllabus = json.dumps({"chapters": [{"id": 1}, {"id": 2}, {"id": 3}]})
    progress = json.dumps({"1": {"completed": True, "quiz_score": 80}, "2": {"completed": True, "quiz_score": 60},
                           "3": {"completed": False, "quiz_score": 0}})
    db.execute("INSERT INTO user_topics (user_id, learner_id, topic_title, syllabus_json, chapter_progress_json, last_accessed) "
               "VALUES (1, ?, 'Plants', ?, ?, '2026-12-01 10:00:00')", (learner_id, syllabus, progress))
    db.execute("INSERT INTO user_topics (user_id, learner_id, topic_title, syllabus_json) VALUES (1, ?, 'Water', '{}')",
               (learner_id,))
    for state in ["focused", "focused", "focused", "tired"]:
        db.execute("INSERT INTO emotion_logs (learner_id, emotion_state) VALUES (?, ?)", (learner_id, state))
    db.execute("INSERT INTO emotion_logs (learner_id, emotion_state) VALUES (999, 'anxious')")  # someone else
    db.commit()


@pytest.fixture
def capture_report_email(monkeypatch, outbox):
    monkeypatch.setattr(reports, "send_email", lambda to, subject, body: outbox.append(
        {"to": to, "subject": subject, "body": body}))
    return outbox


def test_report_numbers(client, outbox):
    learner = teacher_and_approved_student(client, outbox)
    add_progress(learner["id"])
    report = reports.build_report(learner["id"])
    plants = next(t for t in report["topics"] if t["title"] == "Plants")
    assert (plants["chapters_done"], plants["chapters_total"], plants["average_quiz"]) == (2, 3, 70)
    assert report["chapters_done"] == 2 and report["average_quiz"] == 70
    assert report["moods"] == [{"state": "focused", "percent": 75}, {"state": "tired", "percent": 25}]


def test_empty_report(client, outbox):
    learner = teacher_and_approved_student(client, outbox)
    report = reports.build_report(learner["id"])
    assert report == {"topics": [], "chapters_done": 0, "average_quiz": None, "moods": [], "view_changes": 0, "went_back": 0}
    page = client.get(f"/students/{learner['id']}/report").data
    assert b"No topics started yet" in page and b"No quizzes yet" in page
    assert b"Webcam mood readings" not in page


def test_teacher_sees_report_with_mood_caveat(client, outbox):
    learner = teacher_and_approved_student(client, outbox)
    add_progress(learner["id"])
    page = client.get(f"/students/{learner['id']}/report").data
    assert b"Aarav's learning report" in page
    assert b"Focused: 75% of readings" in page
    assert b"not a diagnosis" in page
    assert b"Send report to parent" in page


def test_sharing_emails_parent_a_private_snapshot(client, capture_report_email):
    outbox = capture_report_email
    learner = teacher_and_approved_student(client, outbox)
    add_progress(learner["id"])
    client.post(f"/students/{learner['id']}/report", data={"note": "Great week! <script>alert(1)</script>"})
    email = outbox[-1]
    assert email["to"] == "aarav.parent@example.com"
    assert "Msiyer has shared a learning report for Aarav" in email["body"]

    # Progress after sharing does not change what the parent sees.
    db = get_db()
    db.execute("DELETE FROM user_topics")
    db.commit()

    parent = client.application.test_client()
    page = parent.get(consent_path(email)).data
    assert b"Shared by Msiyer" in page
    assert b"Plants" in page
    assert b"&lt;script&gt;" in page and b"<script>alert(1)" not in page
    assert b"Send report to parent" not in page


def test_failed_email_leaves_no_shared_record(client, outbox, monkeypatch):
    learner = teacher_and_approved_student(client, outbox)

    def fail(*args):
        raise reports.EmailNotSent("SMTPAuthenticationError")
    monkeypatch.setattr(reports, "send_email", fail)
    client.post(f"/students/{learner['id']}/report")
    assert get_db().execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 0
    assert b"couldn&#39;t send the report" in client.get(f"/students/{learner['id']}/report").data


def test_shared_links_reject_tampering_and_expire(client, capture_report_email, monkeypatch):
    outbox = capture_report_email
    learner = teacher_and_approved_student(client, outbox)
    client.post(f"/students/{learner['id']}/report")
    link = consent_path(outbox[-1])
    assert client.get(link[:-3] + "xyz").status_code == 404
    monkeypatch.setattr(reports, "SHARED_LINK_MAX_AGE", -1)
    assert client.get(link).status_code == 410


def test_no_sharing_before_parent_approval(client, outbox):
    signup(client, role="teacher", age=35, username="msiyer", email="iyer@school.in")
    client.post("/students/new", data={"name": "Aarav", "date_of_birth": dob_for_age(11), "parent_email": "p@example.com"})
    learner = learner_row(name="Aarav")
    assert b"once the parent has approved" in client.get(f"/students/{learner['id']}/report").data
    assert client.post(f"/students/{learner['id']}/report").status_code == 400


def test_parent_sees_own_childs_report_without_share_form(client, outbox):
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    client.post("/students/new", data={"name": "Kabir", "date_of_birth": dob_for_age(9), "confirm_guardian": "yes"})
    learner = learner_row(name="Kabir")
    page = client.get(f"/students/{learner['id']}/report").data
    assert b"Kabir's learning report" in page and b"Send report" not in page


def test_reports_are_private(client, outbox):
    learner = teacher_and_approved_student(client, outbox)
    client.get("/logout")
    signup(client, role="teacher", age=35, username="other", email="other@school.in")
    assert client.get(f"/students/{learner['id']}/report").status_code == 404
    assert client.post(f"/students/{learner['id']}/report").status_code == 404
    client.get("/logout")
    assert "/login" in client.get(f"/students/{learner['id']}/report").headers["Location"]


def test_reports_closed_in_student_mode(client, outbox):
    learner = teacher_and_approved_student(client, outbox)
    client.post(f"/students/{learner['id']}/start")
    client.post("/pin", data={"pin": "2468", "confirm_pin": "2468", "learner_id": learner["id"]})
    assert client.get(f"/students/{learner['id']}/report").headers["Location"].endswith("/unlock")


def test_old_parent_view_is_gone(client, outbox):
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    assert client.get("/parent-dashboard").status_code == 404
