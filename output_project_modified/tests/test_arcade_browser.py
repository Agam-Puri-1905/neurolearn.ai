"""Answer Slice, Sort Catcher and Memory Pairs in a real browser, at phone width.

The fake lesson's quiz is: "Q?" (a / b, answer a) and "R?" (c / d, answer d).
"""
import pytest

pytest.importorskip("playwright.sync_api")

from test_game_browser import browser_page, fits_phone  # noqa: E402,F401

ANSWERS = {"Q?": "a", "R?": "d"}


def open_arcade(page, base, game, speed=None):
    page.goto(f"{base}/game/1")
    page.wait_for_selector("#game-settings")
    if speed:
        page.locator(f'input[name="game-speed"][value="{speed}"]').check(force=True)
    page.locator(f'input[name="game-choice"][value="{game}"]').check(force=True)
    page.wait_for_function("document.querySelector('#game-title').textContent.length > 0")


def press_right_bubble(page):
    question = page.inner_text("#slice-question")
    labels = page.locator(".slice-bubble").all_inner_texts()
    number = next(i for i, t in enumerate(labels) if t.split("\n")[-1].strip() == ANSWERS[question]) + 1
    page.keyboard.press(str(number))


def test_picker_offers_the_new_games(browser_page):
    page, base, errors = browser_page
    page.goto(f"{base}/game/1")
    names = page.locator('input[name="game-choice"]').evaluate_all("els => els.map(e => e.dataset.title)")
    assert names == ["Answer Slice", "Sort Catcher", "Memory Pairs"] and not errors   # the fake lesson has no own game


def test_answer_slice_with_number_keys_in_calm_speed(browser_page):
    page, base, errors = browser_page
    open_arcade(page, base, "slice", speed="calm")
    for _ in range(2):
        press_right_bubble(page)
        assert "Right!" in page.inner_text("#game-feedback")
        page.get_by_role("button", name="Next").or_(page.get_by_role("button", name="Finish")).click()
    assert page.is_visible("#game-overlay") and "20 points" in page.inner_text("#overlay-msg")
    assert fits_phone(page) and not errors


def test_bubbles_float_up_and_pause_stops_them(browser_page):
    page, base, _ = browser_page
    open_arcade(page, base, "slice", speed="calm")
    where = "document.querySelector('.slice-bubble').style.transform"
    first = page.evaluate(where)
    page.wait_for_timeout(600)
    assert page.evaluate(where) != first                            # moving
    page.get_by_role("button", name="Pause").click()
    paused = page.evaluate(where)
    page.wait_for_timeout(600)
    assert page.evaluate(where) == paused                           # stopped


def test_a_wrong_bubble_is_crossed_out_in_words_too(browser_page):
    page, base, _ = browser_page
    open_arcade(page, base, "slice", speed="arcade")
    question = page.inner_text("#slice-question")
    wrong = next(b for b in page.locator(".slice-bubble").all() if b.inner_text().split("\n")[-1].strip() != ANSWERS[question])
    wrong.evaluate("b => b.click()")
    assert "Not that one" in page.inner_text("#game-feedback")
    assert wrong.get_attribute("aria-label").startswith("Not this one") and wrong.is_disabled()


def test_swiping_across_a_bubble_slices_it(browser_page):
    page, base, _ = browser_page
    open_arcade(page, base, "slice", speed="calm")
    page.get_by_role("button", name="Pause").click()
    question = page.inner_text("#slice-question")
    page.evaluate("document.querySelectorAll('.slice-bubble').forEach((b, i) => b.style.transform = `translate(${10 + i * 160}px, 120px)`)")
    target = next(b for b in page.locator(".slice-bubble").all() if b.inner_text().split("\n")[-1].strip() == ANSWERS[question])
    box = target.bounding_box()
    page.mouse.move(box["x"] - 5, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=5)
    page.mouse.up()
    assert "Right!" in page.inner_text("#game-feedback")


def test_less_movement_keeps_everything_still(browser_page):
    page, base, errors = browser_page
    page.emulate_media(reduced_motion="reduce")
    open_arcade(page, base, "slice")
    assert "is-still" in page.get_attribute(".game-arena", "class")
    assert page.is_hidden("text=Pause") and page.evaluate("document.querySelector('.slice-bubble').style.transform") == ""
    press_right_bubble(page)
    assert "Right!" in page.inner_text("#game-feedback") and not errors


def test_sort_catcher_with_arrow_keys(browser_page):
    page, base, errors = browser_page
    open_arcade(page, base, "catcher", speed="calm")
    for _ in range(4):
        fact = page.inner_text("#catch-card")
        question, answer = fact.split(" Answer: ")
        truth = ANSWERS[question] == answer.strip()
        page.keyboard.press("ArrowLeft" if truth else "ArrowRight")
        page.keyboard.press("ArrowDown")                            # drop it now
        page.wait_for_function("document.querySelector('#game-feedback').textContent.includes('It')")
        assert "Right!" in page.inner_text("#game-feedback")
        page.get_by_role("button", name="Next").or_(page.get_by_role("button", name="Finish")).click()
    assert page.is_visible("#game-overlay") and "40 points" in page.inner_text("#overlay-msg")
    assert fits_phone(page) and not errors


def test_sort_catcher_by_tapping_a_basket(browser_page):
    page, base, _ = browser_page
    page.emulate_media(reduced_motion="reduce")
    open_arcade(page, base, "catcher")
    fact = page.inner_text("#catch-card")
    question, answer = fact.split(" Answer: ")
    wrong_basket = "False" if ANSWERS[question] == answer.strip() else "True"
    page.get_by_role("button", name=wrong_basket, exact=True).click()
    feedback = page.inner_text("#game-feedback")
    assert feedback.startswith("Not quite") and "It's" in feedback


def test_memory_pairs(browser_page):
    page, base, errors = browser_page
    open_arcade(page, base, "pairs", speed="calm")
    cards = page.locator(".memory-card")
    assert cards.count() == 4 and "face down" in cards.first.get_attribute("aria-label")
    pairs = page.evaluate("NeuroGames.current.cards.map(c => c.pair)")
    first, second = [i for i, p in enumerate(pairs) if p == pairs[0]]
    other = next(i for i, p in enumerate(pairs) if p != pairs[0])
    cards.nth(first).click()
    cards.nth(other).click()
    assert "Not a pair" in page.inner_text("#game-feedback")
    page.keyboard.press("Tab")                                      # keyboard works too
    cards.nth(second).focus()
    page.keyboard.press("Enter")                                    # third card turns the wrong two back
    cards.nth(first).click()
    assert "A pair!" in page.inner_text("#game-feedback")
    rest = [i for i, p in enumerate(pairs) if p != pairs[0]]
    for i in rest:
        cards.nth(i).click()
    page.wait_for_selector("#game-overlay:not([hidden])")
    assert "all 2 pairs" in page.inner_text("#overlay-msg") and fits_phone(page) and not errors


def test_calm_speed_is_chosen_for_students_with_a_learning_need(client, fake_ai, outbox):
    from helpers import signup, start_topic
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    page = client.get("/game/1").get_data(as_text=True)
    assert 'value="arcade" class="sr-only peer" checked' in page
    with client.session_transaction() as s:
        s["learning_profile"] = {"has_adhd": True}
    page = client.get("/game/1").get_data(as_text=True)
    assert 'value="calm" class="sr-only peer" checked' in page
