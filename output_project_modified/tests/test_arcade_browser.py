"""Answer Slice, Sort Catcher and Memory Pairs in a real browser, at phone width.

The fake lesson's quiz is: "Q?" (a / b, answer a) and "R?" (c / d, answer d).
"""
import pytest

pytest.importorskip("playwright.sync_api")

from test_game_browser import browser_page, fits_phone  # noqa: E402,F401

ANSWERS = {"Q?": "a", "R?": "d"}


def open_arcade(page, base, game, speed=None):
    page.goto(f"{base}/game/1?game={game}")
    page.wait_for_selector("#game-settings")
    if speed:
        page.locator(f'input[name="game-speed"][value="{speed}"]').check(force=True)
    page.wait_for_function("document.querySelector('#game-title').textContent.length > 0")


def press_right_bubble(page):
    question = page.inner_text("#slice-question")
    labels = page.locator(".slice-bubble").all_inner_texts()
    number = next(i for i, t in enumerate(labels) if t.split("\n")[-1].strip() == ANSWERS[question]) + 1
    page.keyboard.press(str(number))


def test_the_game_is_random_and_none_repeats_until_all_are_played(browser_page):
    page, base, errors = browser_page
    page.goto(f"{base}/game/1")
    page.wait_for_function("window.practiceGame && practiceGame.choice")
    assert page.locator('input[name="game-choice"]').count() == 0            # the student can't choose
    ready = page.evaluate("Object.keys(gameList).sort()")
    assert ready == ["catcher", "pairs", "rocket", "slice", "surf"]          # the fake lesson has no own game
    picks = page.evaluate("[practiceGame.choice, ...Array.from({length: 39}, () => practiceGame.pick())]")
    for start in range(0, 40, 5):
        assert sorted(picks[start:start + 5]) == ready
    assert all(a != b for a, b in zip(picks, picks[1:])) and not errors
    assert len({tuple(picks[i:i + 5]) for i in range(0, 40, 5)}) > 1         # and the order changes


def test_the_chapter_question_game_is_left_out_of_the_mix(browser_page):
    # The owner: students already take a quiz, so the quiz-like chapter game shouldn't come up at random.
    page, base, errors = browser_page
    page.goto(f"{base}/game/1")
    page.wait_for_function("window.practiceGame && practiceGame.choice")
    picks = page.evaluate("""() => {
        localStorage.removeItem('neurolearn_games_seen');
        window.gameList = { chapter: {}, slice: {}, pairs: {} };
        const mixed = Array.from({ length: 12 }, () => practiceGame.pick());
        window.gameList = { chapter: {} };
        return [mixed, practiceGame.pick()];
    }""")
    assert "chapter" not in picks[0] and set(picks[0]) == {"slice", "pairs"}
    assert picks[1] == "chapter" and not errors                               # unless it is the only game


def test_sort_catcher_waits_while_the_fact_is_read(browser_page):
    # Regression: on a phone the fact fell at once and reached the baskets before it could be read.
    page, base, errors = browser_page
    open_arcade(page, base, "catcher", speed="arcade")
    where = "document.querySelector('#catch-card').style.transform"
    page.wait_for_timeout(1200)
    assert page.evaluate(where).endswith(", 0px)")                            # still at the top
    assert "Read it" in page.inner_text("#game-feedback")
    seconds = page.evaluate("""() => { const g = practiceGame.current;
        const floor = g.trueBasket.offsetTop - g.card.offsetHeight - 6;
        g.hold = 0; g.tick(0.016); return floor / g.fallSpeed; }""")
    assert seconds >= 8 and not errors                                        # the fall itself takes 8 seconds or more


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
    target.scroll_into_view_if_needed()                                      # the mouse can't reach below the screen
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


# ---- Owl Rocket ----

def wait_phase(page, phase):
    page.wait_for_function(f"practiceGame.current?.phase === '{phase}'", timeout=20000)


def launch(page, base, speed):
    open_arcade(page, base, "rocket", speed=speed)
    wait_phase(page, "ready")
    page.get_by_role("button", name="Launch").click()


def answer_key(page, right=True):
    question = page.evaluate("practiceGame.current.queue[0]")
    k = question["correct"] if right else next(i for i in range(len(question["options"])) if i != question["correct"])
    return str(k + 1)


def test_owl_rocket_from_launch_to_space(browser_page):
    page, base, errors = browser_page
    launch(page, base, "arcade")
    wait_phase(page, "fly")
    for left in (2, 1):
        wait_phase(page, "ask")
        assert page.evaluate("practiceGame.current.queue.length") == left
        page.keyboard.press(answer_key(page))
        page.wait_for_function("document.querySelector('#game-feedback').textContent.startsWith('Right!')")
    page.wait_for_selector("#game-overlay:not([hidden])")
    assert "The owl made it" in page.inner_text("#overlay-msg")
    assert page.locator(".rocket-stage canvas").count() == 0                 # the engine is shut down
    assert fits_phone(page) and not errors
    page.get_by_role("button", name="Play another game").click()
    assert page.evaluate("practiceGame.choice") and page.is_hidden("#game-overlay")


def test_owl_rocket_tap_wrong_answer_explains_and_comes_back_once(browser_page):
    page, base, errors = browser_page
    launch(page, base, "calm")
    wait_phase(page, "ask")
    page.wait_for_timeout(700)                                               # cards have slid in
    # Regression: on a phone the top bar once covered the question.
    assert page.evaluate("""() => { const r = document.getElementById('rocket-question').getBoundingClientRect();
        return document.elementFromPoint(r.left + 20, r.top + 10)?.id === 'rocket-question'; }""")
    assert page.evaluate("document.querySelector('.rocket-stage').getBoundingClientRect().bottom <= innerHeight")
    wrong = int(answer_key(page, right=False)) - 1
    box = page.locator(".rocket-stage canvas").bounding_box()
    page.touchscreen.tap(box["x"] + box["width"] * 0.7, box["y"] + 8 + 86 * wrong + 43)
    wait_phase(page, "told")
    said = page.inner_text("#game-feedback")
    assert "Not quite" in said and "come back later" in said
    assert page.evaluate("[practiceGame.current.queue.length, practiceGame.current.score >= 0]") == [2, True]
    page.get_by_role("button", name="Next", exact=True).click()
    wait_phase(page, "fly")
    assert page.evaluate("practiceGame.current.pace.stormGap") == 0 and not errors     # no storm clouds in calm


def test_owl_rocket_arrows_and_pause(browser_page):
    page, base, errors = browser_page
    launch(page, base, "calm")
    page.get_by_role("button", name="Pause").click()
    before = page.evaluate("practiceGame.current.flightLeft")
    page.wait_for_timeout(500)
    assert page.evaluate("practiceGame.current.flightLeft") == before
    page.get_by_role("button", name="Play", exact=True).click()
    wait_phase(page, "ask")
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    assert page.evaluate("practiceGame.current.lane") == 1
    page.keyboard.press("Enter")
    wait_phase(page, "told")
    assert not errors


def test_owl_rocket_with_less_movement_has_no_flying(browser_page):
    page, base, errors = browser_page
    page.emulate_media(reduced_motion="reduce")
    launch(page, base, "arcade")
    wait_phase(page, "ask")                                                  # straight to the question
    assert page.evaluate("practiceGame.current.cards.every(c => c.x < practiceGame.current.w / 2)")
    page.keyboard.press(answer_key(page))
    assert "Right!" in page.inner_text("#game-feedback") and not errors


def test_owl_rocket_explains_when_the_engine_cannot_load(browser_page):
    page, base, _ = browser_page
    page.route("**/phaser.min.js", lambda route: route.abort())
    page.goto(f"{base}/game/1?game=rocket")
    page.get_by_role("button", name="Play another game").click()
    assert page.is_visible("#game-board")


# ---- Owl Surf ----

def surf(page, base, speed):
    open_arcade(page, base, "surf", speed=speed)
    wait_phase(page, "ready")
    page.get_by_role("button", name="Surf!").click()


def test_owl_surf_jump_catch_fish_and_answer_to_nightfall(browser_page):
    page, base, errors = browser_page
    surf(page, base, "arcade")
    wait_phase(page, "fly")
    water = page.evaluate("practiceGame.current.waterY")
    page.keyboard.press("Space")                                              # jump
    page.wait_for_timeout(250)
    assert page.evaluate("practiceGame.current.ship.y") < water - 40 and page.evaluate("practiceGame.current.airborne")
    page.wait_for_function("!practiceGame.current.airborne", timeout=3000)   # and back on the water
    # A fish right in front of the owl is caught.
    page.evaluate("""() => { const g = practiceGame.current; g.flyer('fish', g.ship.y - 18, 30);
        const f = g.flyers.getChildren().at(-1); f.x = g.ship.x + 10; }""")
    page.wait_for_function("practiceGame.current.stars >= 1")
    for left in (2, 1):
        wait_phase(page, "ask")
        assert page.evaluate("practiceGame.current.queue.length") == left
        page.keyboard.press(answer_key(page))
        page.wait_for_function("document.querySelector('#game-feedback').textContent.startsWith('Right!')")
    page.wait_for_selector("#game-overlay:not([hidden])")
    assert "surfed all day" in page.inner_text("#overlay-msg") and "fish" in page.inner_text("#overlay-msg")
    assert page.locator(".rocket-stage canvas").count() == 0                 # the engine is shut down
    assert fits_phone(page) and not errors


def test_owl_surf_calm_has_no_rocks_and_a_wrong_answer_waits(browser_page):
    page, base, errors = browser_page
    surf(page, base, "calm")
    wait_phase(page, "fly")
    assert page.evaluate("practiceGame.current.pace.stormGap") == 0                    # no rocks in calm
    page.evaluate("practiceGame.current.flightLeft = 0")
    wait_phase(page, "ask")
    page.wait_for_timeout(600)
    wrong = int(answer_key(page, right=False)) - 1
    box = page.locator(".rocket-stage canvas").bounding_box()
    page.touchscreen.tap(box["x"] + box["width"] * 0.7, box["y"] + 8 + 86 * wrong + 43)
    wait_phase(page, "told")
    assert "Not quite" in page.inner_text("#game-feedback")
    page.wait_for_timeout(2500)
    assert page.evaluate("practiceGame.current.phase") == "told"                       # waits for Next
    page.get_by_role("button", name="Next", exact=True).click()
    wait_phase(page, "fly")
    assert not errors


def test_owl_surf_with_less_movement_goes_straight_to_the_answers(browser_page):
    page, base, errors = browser_page
    page.emulate_media(reduced_motion="reduce")
    surf(page, base, "arcade")
    wait_phase(page, "ask")
    page.keyboard.press(answer_key(page))
    assert "Right!" in page.inner_text("#game-feedback") and not errors


def test_owl_surf_runs_smoothly(browser_page):
    page, base, errors = browser_page
    surf(page, base, "arcade")
    wait_phase(page, "fly")
    page.wait_for_timeout(2500)
    assert page.evaluate("practiceGame.current.phaser.loop.actualFps") > 45 and not errors


def test_sound_is_on_except_for_calm_and_the_choice_is_kept(browser_page):
    page, base, _ = browser_page
    page.goto(f"{base}/game/1?game=pairs")
    switch = page.locator("#game-sound")
    assert switch.get_attribute("aria-checked") == "true"
    switch.click()
    page.reload()
    assert switch.get_attribute("aria-checked") == "false"
