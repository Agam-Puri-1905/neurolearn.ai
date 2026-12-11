"""The practice game in a real browser: phone width, keyboard only, and every game type.

Needs Playwright (requirements-dev.txt) and its browser: python -m playwright install chromium-headless-shell
"""
import json
import threading

import pytest

playwright_api = pytest.importorskip("playwright.sync_api")

import app as app_module  # noqa: E402
from db import get_db  # noqa: E402
from helpers import signup, start_topic  # noqa: E402

GAMES = {
    "true_false_blitz": [{"statement": "Plants make food from light.", "answer": True, "explanation": "That is photosynthesis."},
                         {"statement": "Roots make oxygen.", "answer": False, "explanation": "Leaves release oxygen."}],
    "sequence_sort": [{"id": "a", "text": "Light reaches the leaf", "correct_position": 1},
                      {"id": "b", "text": "Chlorophyll traps the light", "correct_position": 2},
                      {"id": "c", "text": "Glucose is made", "correct_position": 3}],
    "concept_connect": [{"id": "1", "left": "Chlorophyll", "right": "Green pigment"},
                        {"id": "2", "left": "Stomata", "right": "Tiny pores in leaves"}],
    "code_drop": [{"question": "Which prints hello?", "expected_code": "print('hello')",
                   "choices": ["echo hello", "print('hello')", "say hello"]}],
}


@pytest.fixture
def browser_page(client, fake_ai, outbox):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    from werkzeug.serving import make_server
    server = make_server("127.0.0.1", 0, app_module.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    cookie = client.get_cookie("session")
    with playwright_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as error:   # browser not downloaded on this machine
            server.shutdown()
            pytest.skip(f"No Playwright browser: {type(error).__name__}")
        context = browser.new_context(viewport={"width": 360, "height": 740}, has_touch=True)
        context.add_cookies([{"name": "session", "value": cookie.value, "domain": "127.0.0.1", "path": "/"}])
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        base = f"http://127.0.0.1:{server.server_port}"
        yield page, base, errors
        browser.close()
    server.shutdown()


def use_game(game_type):
    db = get_db()
    row = db.execute("SELECT topic_id, data_json FROM chapters WHERE chapter_id = 1").fetchone()
    chapter = json.loads(row["data_json"])
    chapter.update({"game_type": game_type, "game_items": GAMES[game_type], "game_title": "Practice"})
    db.execute("UPDATE chapters SET data_json = ? WHERE chapter_id = 1", (json.dumps(chapter),))
    db.commit()


def open_game(page, base, game_type):
    use_game(game_type)
    page.goto(f"{base}/game/1?game=chapter")
    page.wait_for_selector("#game-board > *")


def fits_phone(page):
    return page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_true_false_with_the_keyboard_only(browser_page):
    page, base, errors = browser_page
    open_game(page, base, "true_false_blitz")
    assert page.evaluate("document.activeElement.textContent") == "True"     # focus starts on the answer
    page.keyboard.press("Enter")                                            # True: right
    assert "Right!" in page.inner_text("#game-feedback")
    page.keyboard.press("Enter")                                            # focus moved to Next
    page.keyboard.press("Tab")                                              # True -> False
    page.keyboard.press("Enter")                                            # False: right
    page.keyboard.press("Enter")                                            # Finish
    assert page.is_visible("#game-overlay") and fits_phone(page) and not errors


def test_true_false_explains_a_wrong_answer_and_waits(browser_page):
    page, base, _ = browser_page
    open_game(page, base, "true_false_blitz")
    page.get_by_role("button", name='False', exact=True).click()
    page.wait_for_timeout(1500)                                             # no clock moves the student on
    assert "It's true" in page.inner_text("#game-feedback") and page.get_by_role("button", name="Next").is_visible()


def test_ordering_with_buttons(browser_page):
    page, base, errors = browser_page
    open_game(page, base, "sequence_sort")
    for _ in range(10):
        texts = page.locator("#game-board li span.flex-1").all_inner_texts()
        wanted = ["Light reaches the leaf", "Chlorophyll traps the light", "Glucose is made"]
        if texts == wanted:
            break
        i = next(i for i, t in enumerate(texts) if t != wanted[i])
        target = texts.index(wanted[i])
        page.click(f'[aria-label="Move \\"{wanted[i]}\\" up"]') if target > i else None
    page.get_by_role("button", name='Check my order', exact=True).click()
    assert page.is_visible("#game-overlay") and fits_phone(page) and not errors


def test_matching_with_menus(browser_page):
    page, base, errors = browser_page
    open_game(page, base, "concept_connect")
    page.select_option("#match-0", "Tiny pores in leaves")                  # wrong first
    page.select_option("#match-1", "Tiny pores in leaves")
    page.get_by_role("button", name='Check my answers', exact=True).click()
    assert "1 of 2 right" in page.inner_text("#game-feedback") and page.is_hidden("#game-overlay")
    page.select_option("#match-0", "Green pigment")
    page.get_by_role("button", name='Check my answers', exact=True).click()
    assert page.is_visible("#game-overlay") and fits_phone(page) and not errors


def test_code_choice(browser_page):
    page, base, errors = browser_page
    open_game(page, base, "code_drop")
    page.get_by_role("button", name='echo hello', exact=True).click()
    assert "Not quite" in page.inner_text("#game-feedback")
    page.get_by_role("button", name="print('hello')", exact=True).click()
    assert page.is_visible("#game-overlay") and not errors


def test_touch_targets_are_big_enough(browser_page):
    page, base, _ = browser_page
    open_game(page, base, "sequence_sort")
    heights = page.eval_on_selector_all("#game-board button", "bs => bs.map(b => b.getBoundingClientRect().height)")
    assert heights and min(heights) >= 40
