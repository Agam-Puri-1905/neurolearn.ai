"""Every account page renders in each state, and the mailer behaves safely."""
import smtplib

import pytest

from helpers import consent_path, dob_for_age, signup
from utils import mailer


@pytest.mark.parametrize("path", ["/", "/login", "/signup", "/signup?role=parent",
                                  "/signup?role=teacher", "/signup?role=child"])
def test_public_pages_render(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert b"Continue as Guest" not in response.data


def test_home_page_offers_three_ways_in(client):
    page = client.get("/").data
    assert b"I'm a Student" in page and b"I'm a Parent" in page and b"I'm a Teacher" in page


def test_teacher_pages_render(client, outbox):
    signup(client, role="teacher", age=35, username="msiyer", email="iyer@school.in")
    assert b"No students yet" in client.get("/students").data
    assert b"Parent or guardian" in client.get("/students/new").data
    assert client.get("/pin").status_code == 200
    client.post("/students/new", data={"name": "Aarav", "date_of_birth": dob_for_age(11),
                                       "parent_email": "p@example.com"})
    page = client.get("/students").data
    assert b"Waiting for parent approval" in page and b"Resend parent email" in page
    assert client.get("/parent-form?learner_id=1").status_code == 200
    assert client.get("/").status_code == 200
    # Resending from the student card sends another email.
    client.post("/students/1/resend")
    assert len(outbox) == 2


def test_student_pages_render(client, outbox):
    signup(client, age=14, parent_email="mum@example.com")
    assert b"Almost there" in client.get("/consent/waiting").data
    assert b"waiting for a parent" in client.get("/").data
    client.post(consent_path(outbox[0]), data={"decision": "approve", "guardian_name": "Asha", "confirm_guardian": "yes"})
    client.get("/consent/waiting")
    assert b"Upload Your Source Material" in client.get("/").data
    assert client.get("/dashboard").status_code == 200
    assert b"Already answered" in client.get(consent_path(outbox[0])).data


def test_upload_errors_are_explained(client, outbox):
    signup(client)
    response = client.post("/upload", data={"content_type": "text", "text_input": "   "})
    assert response.status_code == 400 and "paste the text" in response.get_json()["error"]
    response = client.post("/upload", data={"content_type": "file"})
    assert response.status_code == 400 and "choose a PDF" in response.get_json()["error"]


# --- Mailer ---

def test_mailer_without_settings_refuses_on_a_server(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    with pytest.raises(mailer.EmailNotSent):
        mailer.send_email("p@example.com", "Hi", "body")


def test_mailer_in_debug_prints_only_links(monkeypatch, capsys):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setenv("FLASK_DEBUG", "1")
    mailer.send_email("p@example.com", "Approve Riya", "Riya wants to join. https://x.test/consent/abc")
    printed = capsys.readouterr().out
    assert "https://x.test/consent/abc" in printed
    assert "p@example.com" not in printed and "Riya" not in printed


class FakeSMTP:
    sent = []

    def __init__(self, host, port, timeout):
        self.host = host

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        if password == "wrong":
            raise smtplib.SMTPAuthenticationError(535, b"bad login for p@example.com")

    def send_message(self, message):
        FakeSMTP.sent.append(message)


def test_mailer_sends_through_smtp(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setenv("SMTP_PASSWORD", "right")
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    mailer.send_email("p@example.com", "Hello", "body")
    assert FakeSMTP.sent[-1]["To"] == "p@example.com"


def test_mailer_errors_never_contain_addresses(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setenv("SMTP_PASSWORD", "wrong")
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    with pytest.raises(mailer.EmailNotSent) as error:
        mailer.send_email("p@example.com", "Hello", "body")
    assert "p@example.com" not in str(error.value)
