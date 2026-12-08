"""Student pages in the Calm Paper design: they load, use the shared palette, and stay calm."""
import re

import pytest

from helpers import signup, start_topic

STUDENT_PAGES = ["/dashboard", "/chapters", "/learn/1", "/quiz/1", "/game/1", "/results/1", "/onboarding", "/loading"]
HARD_CODED_COLOUR = re.compile(r'style="[^"]*(#[0-9a-fA-F]{3,6}\b|rgba?\()')


@pytest.fixture
def anna(client, fake_ai, outbox):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    return client


@pytest.mark.parametrize("path", STUDENT_PAGES)
def test_student_pages_use_the_shared_palette(anna, path):
    response = anna.get(path)
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert not HARD_CODED_COLOUR.search(page)          # colours come from the palette, so dark mode works
    assert "gradient" not in page
    assert "animate-pulse" not in page and "animate-bounce" not in page   # no looping decoration
    assert page.count("<h1") == 1                       # one main heading per page


def test_results_before_any_quiz_does_not_crash(anna):
    # Regression: the page compared a missing score with 70 and failed with a server error.
    page = anna.get("/results/1").get_data(as_text=True)
    assert 'id="score-text">0<' in page


def test_results_after_a_quiz(anna):
    anna.post("/api/submit-quiz", json={"chapter_id": 1, "answers": [0, 1]})
    page = anna.get("/results/1").get_data(as_text=True)
    assert "Great work" in page and 'id="score-text">100<' in page and "Try the quiz again" in page


def test_results_no_longer_offers_a_mood_picture(anna):
    # The "Learning DNA" picture mixed webcam mood readings into a shareable image.
    assert "dna" not in anna.get("/results/1").get_data(as_text=True).lower()


def test_lesson_music_starts_off_and_old_text_buttons_are_gone(anna):
    page = anna.get("/learn/1").get_data(as_text=True)
    assert 'id="ambience-toggle" class="setting-switch" role="switch" aria-checked="false"' in page
    assert 'id="ambience-volume-row"' in page and "font-increase" not in page
    assert 'id="break-dialog"' in page and 'role="dialog"' in page


def test_game_page_always_offers_a_way_to_the_quiz(anna):
    page = anna.get("/game/1").get_data(as_text=True)
    assert 'href="/quiz/1"' in page and "Skip to the quiz" in page


def test_chapters_say_which_are_locked_in_words_not_only_an_icon(anna):
    page = anna.get("/chapters").get_data(as_text=True)
    assert "0 of 2" in page and "Finish chapter 1 to open this" in page and "Locked:" in page
    anna.post("/api/submit-quiz", json={"chapter_id": 1, "answers": [0, 1]})
    page = anna.get("/chapters").get_data(as_text=True)
    assert "1 of 2" in page and "Done:" in page and "Finish chapter 1" not in page


ADULT_AND_PUBLIC_PAGES = ["/", "/login", "/signup"]


@pytest.mark.parametrize("path", ADULT_AND_PUBLIC_PAGES)
def test_public_pages_use_the_shared_palette(client, path):
    page = client.get(path).get_data(as_text=True)
    assert not HARD_CODED_COLOUR.search(page) and "gradient" not in page and page.count("<h1") == 1


def test_landing_page_explains_arcs_and_sdgs_without_clinical_claims(client):
    page = client.get("/").get_data(as_text=True)
    assert "ARCS" in page and "SDG 4" in page and "SDG 8" in page and "SDG 10" in page
    assert "clinical" not in page.lower() and "maximum retention" not in page.lower()


def test_profile_form_no_longer_claims_nothing_is_stored(client, outbox):
    from helpers import dob_for_age, learner_row
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    client.post("/students/new", data={"name": "Kabir", "date_of_birth": dob_for_age(10), "confirm_guardian": "yes"})
    kabir = learner_row(name="Kabir")
    page = client.get(f"/parent-form?learner_id={kabir['id']}").get_data(as_text=True)
    assert "No data is stored" not in page and "saved to Kabir's account" in page
    assert not HARD_CODED_COLOUR.search(page)


def test_tick_marks_are_real_ticks_not_garbled_text():
    # Regression: the tick was saved as "\u00b93" (shown as "¹3") on every chosen option card.
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    for path in [root / "static/css/styles.css", *root.glob("templates/*.html")]:
        assert "\u00b93" not in path.read_text(encoding="utf-8"), path.name
    tick = chr(92) + "2713"                              # the CSS code for a tick
    assert f'content: "{tick}"' in (root / "static/css/styles.css").read_text(encoding="utf-8")
