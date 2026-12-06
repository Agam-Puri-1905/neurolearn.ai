"""Lesson set-up choices (name, style, voice, mood, language) are checked on the server."""
import pytest

from helpers import signup


def choose(client, **body):
    return client.post("/onboarding", json={"name": "Anna", "style": "focus", "voice": "standard_female",
                                             "emotion": "okay", "preferred_language": "en", **body})


def saved(client):
    with client.session_transaction() as s:
        return (s["student_name"], s["cognitive_style"], s["gender"], s["emotion"], s["preferred_language"])


def test_good_choices_are_saved(client, outbox):
    signup(client, username="anna", email="anna@example.com")
    reply = choose(client, name="  Anu  ", style="energy", voice="fun_male", emotion="tired", preferred_language="hi")
    assert reply.status_code == 200 and reply.get_json()["redirect"].endswith("/loading")
    assert saved(client) == ("Anu", "energy", "fun_male", "tired", "hi")


@pytest.mark.parametrize("field, bad", [
    ("style", "hyper"), ("voice", "robot"), ("emotion", "<b>sad</b>"), ("preferred_language", "fr"),
    ("style", 5), ("voice", None), ("emotion", ["okay"]),
])
def test_unknown_choices_are_refused(client, outbox, field, bad):
    signup(client, username="anna", email="anna@example.com")
    reply = choose(client, **{field: bad})
    assert reply.status_code == 400 and "error" in reply.get_json()


@pytest.mark.parametrize("bad_name", ["", "   ", "x" * 41, 7, None])
def test_name_must_be_sensible(client, outbox, bad_name):
    signup(client, username="anna", email="anna@example.com")
    reply = choose(client, name=bad_name)
    assert reply.status_code == 400 and "name" in reply.get_json()["error"]


def test_missing_choices_use_calm_defaults(client, outbox):
    signup(client, username="anna", email="anna@example.com")
    with client.session_transaction() as s:
        s["student_name"] = "Anna"
    assert client.post("/onboarding", json={}).status_code == 200
    assert saved(client) == ("Anna", "focus", "standard_female", "okay", "en")


def test_not_json_is_refused(client, outbox):
    signup(client, username="anna", email="anna@example.com")
    assert client.post("/onboarding", data="name=Anna").status_code == 400


def test_page_shows_every_choice_as_a_real_radio_button(client, outbox):
    signup(client, username="anna", email="anna@example.com")
    page = client.get("/onboarding").get_data(as_text=True)
    assert page.count('type="radio"') == 2 + 4 + 4 + 5   # style, voice, mood, language
    assert 'class="hidden peer"' not in page               # hidden radios can't be reached by keyboard
