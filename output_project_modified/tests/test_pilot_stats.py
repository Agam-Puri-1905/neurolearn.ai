"""The private pilot numbers page: owner only, totals only."""
import pytest

from helpers import signup, start_topic


@pytest.fixture
def owner_env(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAMES", " Owner , someone ")


def test_hidden_from_everyone_when_no_owner_is_set(client, outbox, monkeypatch):
    monkeypatch.delenv("ADMIN_USERNAMES", raising=False)
    signup(client, role="teacher", age=35, username="owner", email="owner@example.com")
    assert client.get("/admin/pilot").status_code == 404


def test_hidden_from_signed_out_visitors_and_other_users(client, outbox, owner_env):
    assert client.get("/admin/pilot").status_code == 404
    signup(client, role="teacher", age=35, username="tara", email="tara@example.com")
    assert client.get("/admin/pilot").status_code == 404


def test_owner_sees_totals_without_names_or_student_work(client, outbox, fake_ai, owner_env):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    client.post("/api/submit-quiz", json={"chapter_id": 1, "answers": [0, 1]})
    client.get("/logout")
    signup(client, role="teacher", age=35, username="owner", email="owner@example.com")
    page = client.get("/admin/pilot").get_data(as_text=True)
    assert "Pilot numbers" in page and "Quizzes taken" in page and "100%" in page
    for private in ("anna", "Anna", "Plants make food", "anna@example.com"):
        assert private not in page


def test_page_with_no_activity_yet(client, outbox, owner_env):
    signup(client, role="teacher", age=35, username="owner", email="owner@example.com")
    page = client.get("/admin/pilot").get_data(as_text=True)
    assert "No quizzes yet" in page and page.count("<h1") == 1
