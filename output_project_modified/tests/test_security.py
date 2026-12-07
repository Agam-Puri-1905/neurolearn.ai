"""Forged-post (CSRF) protection and limits on password guessing."""
import re

import pytest

import app as app_module
from helpers import signup


@pytest.fixture
def guarded(client, monkeypatch):
    """A client with the forged-post check switched on, as in real use."""
    monkeypatch.setitem(app_module.app.config, "CSRF_ENABLED", True)
    return client


def token_from(page):
    return re.search(r'name="csrf-token" content="([^"]+)"', page).group(1)


def test_a_form_posted_without_the_page_secret_is_refused(guarded):
    reply = guarded.post("/login", data={"login_id": "anna", "password": "x"})
    assert reply.status_code == 400 and b"refresh the page" in reply.data


def test_a_form_with_the_page_secret_works(guarded):
    page = guarded.get("/login").get_data(as_text=True)
    token = token_from(page)
    assert f'name="csrf_token" value="{token}"' in page
    reply = guarded.post("/login", data={"login_id": "anna", "password": "x", "csrf_token": token})
    assert reply.status_code == 401          # reached the password check


@pytest.mark.parametrize("header", [None, "wrong", "héllo"])
def test_page_requests_without_the_right_secret_are_refused(guarded, header):
    guarded.get("/")
    headers = {"X-CSRF-Token": header} if header else {}
    reply = guarded.post("/api/battle/end", json={"roomCode": "x"}, headers=headers)
    assert reply.status_code == 400 and "refresh the page" in reply.get_json()["error"]


def test_page_requests_with_the_secret_work(guarded, outbox):
    token = token_from(guarded.get("/").get_data(as_text=True))
    signup_page = guarded.get("/signup?role=teacher").get_data(as_text=True)
    assert token_from(signup_page) == token   # one secret per browser session
    reply = guarded.post("/api/battle/end", json={"roomCode": "x"}, headers={"X-CSRF-Token": token})
    assert reply.status_code != 400


@pytest.mark.parametrize("path", ["/login", "/signup", "/signup?role=parent"])
def test_every_form_carries_the_secret(client, path):
    page = client.get(path).get_data(as_text=True)
    assert page.count("<form") == page.count('name="csrf_token"')


def test_session_cookie_is_not_sent_by_other_sites(client):
    client.get("/")
    assert app_module.app.config["SESSION_COOKIE_SAMESITE"] == "Lax"


def test_five_wrong_passwords_lock_that_account_for_a_while(client, outbox):
    signup(client, role="teacher", age=35, username="tara", email="tara@example.com")
    client.get("/logout")
    for _ in range(5):
        assert client.post("/login", data={"login_id": "tara", "password": "wrong-pass"}).status_code == 401
    locked = client.post("/login", data={"login_id": "tara", "password": "longpassword"})
    assert locked.status_code == 429 and b"wait 15 minutes" in locked.data
    # Someone else on the same school network can still sign in.
    assert client.post("/login", data={"login_id": "bina", "password": "x"}).status_code == 401


def test_a_right_password_resets_the_count(client, outbox):
    signup(client, role="teacher", age=35, username="tara", email="tara@example.com")
    client.get("/logout")
    for _ in range(4):
        client.post("/login", data={"login_id": "tara", "password": "wrong-pass"})
    assert client.post("/login", data={"login_id": "tara", "password": "longpassword"}).status_code == 302
    client.get("/logout")
    for _ in range(4):
        assert client.post("/login", data={"login_id": "tara", "password": "wrong-pass"}).status_code == 401


def test_lockout_ignores_capital_letters_in_the_username(client):
    for name in ("Tara", "TARA", "tara", "tArA", "taRa"):
        client.post("/login", data={"login_id": name, "password": "x"})
    assert client.post("/login", data={"login_id": "tara", "password": "x"}).status_code == 429


def test_one_address_cannot_try_endless_signups(client):
    for _ in range(60):
        assert client.post("/signup", data={"username": "x"}).status_code == 400
    reply = client.post("/signup", data={"username": "x"})
    assert reply.status_code == 429 and b"Too many tries" in reply.data
