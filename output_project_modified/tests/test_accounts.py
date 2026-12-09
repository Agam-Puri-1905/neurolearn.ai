import html
"""Sign-up, parent consent, teacher/parent section and PIN-locked student mode."""
from datetime import date

import pytest

import accounts
from db import get_db
from helpers import consent_path, dob_for_age, learner_row, signup


# --- Age helpers ---

@pytest.mark.parametrize("dob, expected", [
    (date(2010, 6, 15), 15),   # birthday later this year
    (date(2010, 6, 14), 16),   # birthday today
    (date(2010, 6, 13), 16),   # birthday already passed
])
def test_age_counts_birthdays_correctly(dob, expected):
    assert accounts.age_on(dob, date(2026, 6, 14)) == expected


@pytest.mark.parametrize("age, band", [(5, "5-7"), (7, "5-7"), (8, "8-10"), (13, "11-13"), (16, "14-16"), (17, "16-18"), (40, "16-18")])
def test_age_bands_match_lesson_prompts(age, band):
    assert accounts.age_range_for(age) == band


@pytest.mark.parametrize("text", ["", "not-a-date", "2999-01-01", "1800-01-01", None])
def test_rejects_invalid_dates_of_birth(text):
    assert accounts.parse_dob(text)[0] is None


# --- Student sign-up ---

def test_adult_student_starts_learning_straight_away(client, outbox):
    response = signup(client, age=19)
    assert response.headers["Location"].endswith("/dashboard")
    assert learner_row(name="Riya")["consent_status"] == "not_needed"
    assert outbox == []
    assert client.get("/dashboard").status_code == 200


def test_minor_without_parent_email_is_rejected(client, outbox):
    response = signup(client, age=14)
    assert response.status_code == 400
    assert b"parent&#39;s email" in response.data
    assert get_db().execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_minor_cannot_use_own_email_as_parent(client, outbox):
    response = signup(client, age=14, parent_email="riya@example.com")
    assert response.status_code == 400
    assert outbox == []


def test_minor_waits_for_parent_approval(client, outbox):
    response = signup(client, age=14, parent_email="mum@example.com")
    assert response.headers["Location"].endswith("/consent/waiting")
    assert learner_row(name="Riya")["consent_status"] == "pending"
    assert [e["to"] for e in outbox] == ["mum@example.com"]
    # Every learning page stays closed until the parent approves.
    assert client.get("/dashboard").headers["Location"].endswith("/consent/waiting")
    assert client.post("/upload", data={"content_type": "text", "text_input": "x"}).status_code == 403


def test_parent_approval_opens_the_account(client, outbox):
    signup(client, age=14, parent_email="mum@example.com")
    link = consent_path(outbox[0])
    anonymous = client.application.test_client()

    page = anonymous.get(link)
    assert b"Approve Riya" in page.data
    anonymous.post(link, data={"decision": "approve", "guardian_name": "Asha Mehta",
                               "confirm_guardian": "yes", "allow_camera": "yes"})

    learner = learner_row(name="Riya")
    assert learner["consent_status"] == "approved"
    assert learner["consent_given_by"] == "Asha Mehta"
    assert learner["camera_allowed"] == 1
    # The waiting student is let in on their next visit.
    assert client.get("/consent/waiting").headers["Location"].endswith("/dashboard")
    assert client.get("/dashboard").status_code == 200


def test_approval_needs_name_and_guardian_confirmation(client, outbox):
    signup(client, age=14, parent_email="mum@example.com")
    response = client.post(consent_path(outbox[0]), data={"decision": "approve", "guardian_name": ""})
    assert response.status_code == 400
    assert learner_row(name="Riya")["consent_status"] == "pending"


def test_camera_stays_off_unless_parent_ticks_it(client, outbox):
    signup(client, age=14, parent_email="mum@example.com")
    client.post(consent_path(outbox[0]), data={"decision": "approve", "guardian_name": "Asha", "confirm_guardian": "yes"})
    assert learner_row(name="Riya")["camera_allowed"] == 0


def test_parent_can_decline(client, outbox):
    signup(client, age=14, parent_email="mum@example.com")
    link = consent_path(outbox[0])
    client.post(link, data={"decision": "decline"})
    assert learner_row(name="Riya")["consent_status"] == "declined"
    assert b"said no" in client.get("/consent/waiting").data
    # The link can't be used again to change the answer.
    client.post(link, data={"decision": "approve", "guardian_name": "Asha", "confirm_guardian": "yes"})
    assert learner_row(name="Riya")["consent_status"] == "declined"


def test_tampered_or_expired_links_are_refused(client, outbox, monkeypatch):
    signup(client, age=14, parent_email="mum@example.com")
    link = consent_path(outbox[0])
    assert client.get(link[:-3] + "abc").status_code == 404
    monkeypatch.setattr(accounts, "CONSENT_LINK_MAX_AGE", -1)
    assert client.get(link).status_code == 410


def test_student_can_fix_a_wrong_parent_email(client, outbox):
    signup(client, age=14, parent_email="typo@example.com")
    client.application.config["TESTING"] = True
    with client.session_transaction() as sess:
        sess["consent_sent_at"] = 0  # allow an immediate resend
    client.post("/consent/waiting", data={"parent_email": "mum@example.com"})
    assert learner_row(name="Riya")["parent_email"] == "mum@example.com"
    assert outbox[-1]["to"] == "mum@example.com"


def test_resend_is_rate_limited(client, outbox):
    signup(client, age=14, parent_email="mum@example.com")
    client.post("/consent/waiting")
    assert len(outbox) == 1


def test_failed_email_still_creates_account_and_says_so(client, monkeypatch):
    def fail(*args):
        raise accounts.EmailNotSent("SMTP_HOST is not set")
    monkeypatch.setattr(accounts, "send_email", fail)
    response = signup(client, age=14, parent_email="mum@example.com")
    assert response.headers["Location"].endswith("/consent/waiting")
    assert b"couldn&#39;t email your parent" in client.get("/consent/waiting").data


@pytest.mark.parametrize("field, value", [
    ("username", "ab"), ("username", "has space"), ("email", "not-an-email"),
    ("password", "short"), ("date_of_birth", "2999-01-01"),
])
def test_signup_validates_input(client, outbox, field, value):
    data = {"role": "student", "username": "riya", "email": "riya@example.com",
            "date_of_birth": dob_for_age(20), "password": "longpassword", "confirm_password": "longpassword"}
    data[field] = value
    if field == "password":
        data["confirm_password"] = value
    assert client.post("/signup", data=data).status_code == 400


def test_duplicate_username_and_email_are_rejected(client, outbox):
    signup(client)
    client.get("/logout")
    assert signup(client).status_code == 400


# --- Login ---

def test_login_with_wrong_password_fails(client, outbox):
    signup(client)
    client.get("/logout")
    response = client.post("/login", data={"login_id": "riya", "password": "wrongpassword"})
    assert response.status_code == 401


def test_pending_student_login_goes_to_waiting_page(client, outbox):
    signup(client, age=14, parent_email="mum@example.com")
    client.get("/logout")
    response = client.post("/login", data={"login_id": "riya", "password": "longpassword"})
    assert response.headers["Location"].endswith("/consent/waiting")


# --- Teacher / parent section ---

def test_adults_only_for_teacher_and_parent_accounts(client, outbox):
    assert signup(client, role="teacher", age=16, username="t1", email="t1@example.com").status_code == 400


def teacher_with_student(client, outbox, approve=True):
    signup(client, role="teacher", age=35, username="msiyer", email="iyer@school.in")
    client.post("/students/new", data={"name": "Aarav", "date_of_birth": dob_for_age(11),
                                       "parent_email": "aarav.parent@example.com"})
    if approve:
        client.application.test_client().post(consent_path(outbox[-1]), data={
            "decision": "approve", "guardian_name": "Parent", "confirm_guardian": "yes"})
    return learner_row(name="Aarav")


def test_teacher_adds_student_and_parent_is_emailed(client, outbox):
    learner = teacher_with_student(client, outbox, approve=False)
    assert learner["consent_status"] == "pending"
    assert "Msiyer has added Aarav" in outbox[0]["body"]
    # Can't start until the parent approves.
    client.post(f"/students/{learner['id']}/start")
    assert not client.get("/dashboard").status_code == 200


def test_teacher_must_give_parent_email(client, outbox):
    signup(client, role="teacher", age=35, username="msiyer", email="iyer@school.in")
    response = client.post("/students/new", data={"name": "Aarav", "date_of_birth": dob_for_age(11)})
    assert response.status_code == 400


def test_parent_adds_own_child_with_confirmation(client, outbox):
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    assert client.post("/students/new", data={"name": "Kabir", "date_of_birth": dob_for_age(9)}).status_code == 400
    client.post("/students/new", data={"name": "Kabir", "date_of_birth": dob_for_age(9), "confirm_guardian": "yes"})
    learner = learner_row(name="Kabir")
    assert learner["consent_status"] == "approved"
    assert learner["consent_given_by"] == "Asha"
    assert outbox == []


def test_learning_profile_is_saved_to_the_student(client, outbox):
    learner = teacher_with_student(client, outbox)
    client.post("/parent-form", data={"learner_id": learner["id"], "needs": ["dyslexia_decoding"],
                                      "confidence_level": "not-a-number", "session_length": "999"})
    import json
    profile = json.loads(learner_row(name="Aarav")["profile_json"])
    assert profile["has_dyslexia"] is True
    assert profile["confidence_level"] == "medium"   # bad input falls back instead of crashing
    assert profile["session_length_pref"] == 10


def test_adult_cannot_touch_another_adults_student(client, outbox):
    learner = teacher_with_student(client, outbox)
    client.get("/logout")
    signup(client, role="parent", age=40, username="other", email="other@example.com")
    assert client.post(f"/students/{learner['id']}/start").status_code == 404
    assert client.get(f"/parent-form?learner_id={learner['id']}").headers["Location"].endswith("/students")


# --- Student mode and PIN ---

def start_student_mode(client, outbox):
    learner = teacher_with_student(client, outbox)
    response = client.post(f"/students/{learner['id']}/start")
    assert "/pin" in response.headers["Location"]
    client.post("/pin", data={"pin": "2468", "confirm_pin": "2468", "learner_id": learner["id"]})
    return learner


def test_student_mode_needs_pin_and_locks_adult_pages(client, outbox):
    start_student_mode(client, outbox)
    assert client.get("/dashboard").status_code == 200
    assert client.get("/students").headers["Location"].endswith("/unlock")
    assert client.get("/students/new").headers["Location"].endswith("/unlock")
    assert b"Exit student mode" in client.get("/dashboard").data
    assert b"Sign out" not in client.get("/dashboard").data


def test_correct_pin_unlocks_and_clears_student_data(client, outbox):
    start_student_mode(client, outbox)
    with client.session_transaction() as sess:
        sess["raw_content"] = "Aarav's study notes"
    client.post("/unlock", data={"pin": "2468"})
    assert client.get("/students").status_code == 200
    with client.session_transaction() as sess:
        assert "learner_id" not in sess and "raw_content" not in sess


def test_wrong_pins_lock_out_after_five_tries(client, outbox):
    start_student_mode(client, outbox)
    for _ in range(4):
        assert client.post("/unlock", data={"pin": "0000"}).status_code == 200
    assert client.post("/unlock", data={"pin": "0000"}).status_code == 429
    # Even the right PIN is refused during the lock-out.
    assert client.post("/unlock", data={"pin": "2468"}).status_code == 429


@pytest.mark.parametrize("pin, confirm", [("12", "12"), ("abcd", "abcd"), ("1234", "4321")])
def test_pin_rules(client, outbox, pin, confirm):
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    assert client.post("/pin", data={"pin": pin, "confirm_pin": confirm}).status_code == 400


# --- Data separation and access ---

def test_topics_belong_to_one_student(client, outbox):
    learner = start_student_mode(client, outbox)
    db = get_db()
    db.execute("INSERT INTO user_topics (user_id, learner_id, topic_title) VALUES (1, ?, 'Aarav topic')", (learner["id"],))
    db.execute("INSERT INTO user_topics (user_id, learner_id, topic_title) VALUES (1, 999, 'Someone else')")
    db.commit()
    page = client.get("/dashboard").data
    assert b"Aarav topic" in page and b"Someone else" not in page


@pytest.mark.parametrize("method, path", [
    ("get", "/dashboard"), ("get", "/chapters"), ("get", "/learn/1"), ("get", "/quiz/1"),
    ("get", "/api/quiz-data/1"), ("get", "/api/game-data/1"), ("post", "/api/submit-quiz"),
    ("post", "/api/generate-chapter/1"), ("post", "/upload"), ("get", "/students"), ("get", "/parent-form"),
])
def test_signed_out_visitors_are_turned_away(client, method, path):
    response = getattr(client, method)(path)
    if path.startswith("/api/") or path == "/upload":  # called by page scripts, so they get a JSON error
        assert response.status_code == 401
    else:
        assert response.status_code == 302 and "/login" in response.headers["Location"]


def test_mood_readings_refused_without_camera_permission(client, outbox):
    start_student_mode(client, outbox)
    response = client.post("/api/emotion-log", json={"emotion_state": "focused", "chapter_id": 1})
    assert response.status_code == 403
    assert get_db().execute("SELECT COUNT(*) FROM emotion_logs").fetchone()[0] == 0


# --- Migrations ---

def test_every_migration_rolls_back_and_reapplies(client):
    from db import MIGRATIONS, migrate, rollback
    rollback(0)
    db = get_db()
    assert "date_of_birth" not in [row[1] for row in db.execute("PRAGMA table_info(users)")]
    assert db.execute("SELECT name FROM sqlite_master WHERE name = 'learners'").fetchone() is None
    assert "id" in [row[1] for row in db.execute("PRAGMA table_info(chapters)")]  # old lesson table is back
    migrate()
    db = get_db()
    assert db.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)
    assert [row[1] for row in db.execute("PRAGMA table_info(chapters)")] == ["topic_id", "chapter_id", "data_json"]
    assert db.execute("SELECT name FROM sqlite_master WHERE name = 'leaderboard'").fetchone() is None


# --- Remaining permission paths ---

def test_student_cannot_open_teacher_pages(client, outbox):
    signup(client)
    assert client.get("/students").headers["Location"].endswith("/dashboard")
    assert client.get("/students/new").headers["Location"].endswith("/dashboard")


def test_signed_in_users_skip_login_and_signup(client, outbox):
    signup(client)
    assert client.get("/login").headers["Location"].endswith("/dashboard")
    assert client.get("/signup").headers["Location"].endswith("/dashboard")


def test_waiting_page_needs_sign_in_and_sends_adults_on(client, outbox):
    assert client.get("/consent/waiting").headers["Location"].endswith("/login")
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    assert client.get("/consent/waiting").headers["Location"].endswith("/dashboard")


def test_link_for_a_deleted_student_is_refused(client, outbox):
    signup(client, age=14, parent_email="mum@example.com")
    db = get_db()
    db.execute("DELETE FROM learners")
    db.commit()
    assert client.get(consent_path(outbox[0])).status_code == 404


def test_logins_for_each_kind_of_account(client, outbox):
    signup(client, role="teacher", age=35, username="msiyer", email="iyer@school.in")
    client.get("/logout")
    assert client.post("/login", data={"login_id": "iyer@school.in", "password": "longpassword"}) \
        .headers["Location"].endswith("/students")
    client.get("/logout")
    signup(client, username="adultstudent", email="a@example.com")
    client.get("/logout")
    assert client.post("/login", data={"login_id": "adultstudent", "password": "longpassword"}) \
        .headers["Location"].endswith("/dashboard")


def test_accounts_from_before_date_of_birth_checks_are_told_to_sign_up_again(client):
    from werkzeug.security import generate_password_hash
    db = get_db()
    db.execute("INSERT INTO users (username, email, password_hash, user_type) VALUES ('old', 'old@example.com', ?, 'student')",
               (generate_password_hash("longpassword"),))
    db.commit()
    response = client.post("/login", data={"login_id": "old", "password": "longpassword"})
    assert response.status_code == 403 and b"create a new account" in response.data


def test_teacher_cannot_use_own_email_as_parent(client, outbox):
    signup(client, role="teacher", age=35, username="msiyer", email="iyer@school.in")
    response = client.post("/students/new", data={"name": "Aarav", "date_of_birth": dob_for_age(11),
                                                  "parent_email": "iyer@school.in"})
    assert response.status_code == 400 and outbox == []


def test_adult_student_added_by_teacher_needs_no_consent(client, outbox):
    signup(client, role="teacher", age=35, username="msiyer", email="iyer@school.in")
    client.post("/students/new", data={"name": "Meera", "date_of_birth": dob_for_age(19)})
    assert learner_row(name="Meera")["consent_status"] == "not_needed" and outbox == []


def test_cannot_resend_for_someone_elses_student(client, outbox):
    learner = teacher_with_student(client, outbox, approve=False)
    client.get("/logout")
    signup(client, role="teacher", age=35, username="other", email="other@school.in")
    assert client.post(f"/students/{learner['id']}/resend").status_code == 404
    assert len(outbox) == 1


def test_second_session_reuses_the_pin(client, outbox):
    learner = start_student_mode(client, outbox)
    client.post("/unlock", data={"pin": "2468"})
    assert client.post(f"/students/{learner['id']}/start").headers["Location"].endswith("/dashboard")


def test_setting_pin_without_a_student_returns_to_list(client, outbox):
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    assert client.post("/pin", data={"pin": "1357", "confirm_pin": "1357"}).headers["Location"].endswith("/students")


def test_unlock_page_when_not_in_student_mode(client, outbox):
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    assert client.get("/unlock").headers["Location"].endswith("/students")


def test_email_typed_as_username_is_explained_and_moved(client, outbox):
    # Regression: an email in the Username box only said "letters, numbers, dots..." and people were stuck.
    from helpers import dob_for_age
    reply = client.post("/signup", data={"role": "student", "username": "Riya.Sharma99@example.com", "email": "",
                                         "date_of_birth": dob_for_age(20), "password": "longpassword"})
    page = html.unescape(reply.get_data(as_text=True))
    assert reply.status_code == 400 and "can't be an email address" in page
    assert 'value="Riya.Sharma99"' in page                   # a username is suggested
    assert 'value="riya.sharma99@example.com"' in page       # the email moved to the Email box


def test_spaces_in_username_get_their_own_message(client, outbox):
    page = html.unescape(client.post("/signup", data={"username": "riya sharma"}).get_data(as_text=True))
    assert "can't have spaces" in page


def test_signup_page_warns_about_email_in_username_box(client):
    page = client.get("/signup").get_data(as_text=True)
    assert "Not your email" in page and 'id="username-email-warning"' in page
