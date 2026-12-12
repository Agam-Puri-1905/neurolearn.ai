"""Picture lesson: scene checking, the experience setting, the routes, the voice cache, and a real-browser run."""
import json

import pytest

import app as app_module
from helpers import dob_for_age, learner_row, signup, start_topic
from utils import scenes as scenes_module
from utils import voice
from utils.lesson_checks import LessonInvalid

SAY = "Plants make their own food using sunlight, water and air. This is called photosynthesis and it happens in leaves."


def check(i):
    return {"question": f"Question {i}?", "options": ["Leaves", "Roots", "Rocks"], "answer": 0,
            "why": "Leaves catch the sunlight."}


def raw_scenes(count=6, checks=3):
    """Test lesson: questions on scenes 2, 4 and 6 (index 1, 3, 5), so browser tests see scenes with and without one."""
    with_check = (1, 3, 5)[:checks]
    return {"scenes": [{"heading": f"Idea {i}", "say": SAY, "pictures": ["seedling", "sun", "not_a_picture"],
                        "background": "meadow",
                        **({"moves": [{"sentence": 0, "focus": "seedling", "label": "Plants", "arrow_to": "sun",
                                       "action": "grow"}]} if i == 0 else {}),
                        **({"check": check(with_check.index(i))} if i in with_check else {})}
                       for i in range(count)]}


# ---- clean_scenes ----

def test_clean_scenes_keeps_known_pictures_and_puts_a_question_after_every_second_scene():
    result = scenes_module.clean_scenes(raw_scenes(), allowed=["seedling", "sun"])
    scenes = result["scenes"]
    assert len(scenes) == 6 and scenes[0]["pictures"] == ["seedling", "sun"]
    assert [i for i, s in enumerate(scenes) if "check" in s] == [1, 3, 5]


def test_each_scene_keeps_its_own_question_background_and_moves():
    data = raw_scenes(checks=0)
    for i, scene in enumerate(data["scenes"]):
        scene["check"] = check(i)
    data["scenes"][0].update(background="volcano-lair", moves=[
        {"sentence": 0, "focus": "seedling", "label": "Plants make food today", "arrow_to": "sun", "action": "grow"},
        {"sentence": 0, "focus": "sun"},                             # second move for the same sentence
        {"sentence": 1, "focus": "sun", "arrow_to": "sun", "action": "explode"},
        {"sentence": 9, "focus": "sun"},                             # no such sentence
        {"sentence": True, "focus": "sun"}, {"sentence": 1, "focus": "not_a_picture"}, "nonsense"])
    scenes = scenes_module.clean_scenes(data, allowed=["seedling", "sun"])["scenes"]
    assert all(s["check"]["question"] == f"Question {i}?" for i, s in enumerate(scenes))      # one per scene
    assert scenes[0]["background"] == "plain" and scenes[1]["background"] == "meadow"
    assert scenes[0]["moves"] == [{"sentence": 0, "focus": "seedling", "label": "Plants make food", "arrow_to": "sun",
                                   "action": "grow"}, {"sentence": 1, "focus": "sun"}]


def test_older_replies_with_a_separate_question_list_still_work():
    data = raw_scenes(checks=0)
    data["checks"] = [check(i) for i in range(8)] + [{"question": "Bad", "options": ["a", "a", "b"], "answer": 0}]
    scenes = scenes_module.clean_scenes(data, allowed=["sun"])["scenes"]
    assert [s["check"]["question"] for s in scenes] == [f"Question {i}?" for i in range(6)]
    assert scenes_module.clean_scenes(data, allowed=["sun"])["version"] == scenes_module.SCENES_VERSION


def test_lessons_saved_in_the_old_form_are_made_again_once(lesson):
    client, made, _ = lesson
    import json as _json
    from db import get_db
    db = get_db()
    row = db.execute("SELECT data_json FROM chapters WHERE chapter_id = 1").fetchone()
    chapter = _json.loads(row[0])
    chapter["scenes_data"] = {"lively": {"scenes": [], "version": 1}}
    db.execute("UPDATE chapters SET data_json = ? WHERE chapter_id = 1", (_json.dumps(chapter),))
    db.commit()
    client.post("/api/scenes/1")
    client.post("/api/scenes/1")
    assert made == ["lively"]


def test_scenes_ask_for_a_long_reply_and_never_offer_neo_as_a_picture(monkeypatch):
    # Regression: the AI's default length cut the animated lesson off half-way, so every lesson failed.
    from utils import ai_processor
    asked = {}

    def fake(system_prompt, user_prompt, model=None, long_reply=False):
        asked.update(long_reply=long_reply, prompt=user_prompt)
        return json.dumps(raw_scenes())
    monkeypatch.setattr(ai_processor, "call_llm", fake)
    monkeypatch.setattr(scenes_module, "picture_names", lambda: ["owl", "seedling", "sun"])
    result = scenes_module.generate_scenes({"title": "Plants", "narration_script": "x"})
    pictures_offered = asked["prompt"].split("ONLY from this list: ")[1].split("\n")[0]
    assert asked["long_reply"] and "owl" not in pictures_offered and len(result["scenes"]) == 6


def test_a_long_reply_has_room_and_less_hidden_thinking(monkeypatch):
    from utils import ai_processor
    sent = []

    class Reply:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"choices": [{"message": {"content": "{}"}}]}
    monkeypatch.setattr(ai_processor, "get_ai_client", lambda: ("", "key"))
    monkeypatch.setattr(ai_processor.requests, "post", lambda url, headers, json, timeout: sent.append(json) or Reply())
    ai_processor.call_llm("Reply with JSON only.", "x", model="openai/gpt-oss-120b", long_reply=True)
    ai_processor.call_llm("Reply with JSON only.", "x", model="openai/gpt-oss-120b")
    assert sent[0]["max_completion_tokens"] == 6000 and sent[0]["reasoning_effort"] == "low"
    assert "max_completion_tokens" not in sent[1] and "reasoning_effort" not in sent[1]


def test_clean_scenes_uses_a_default_picture_when_none_are_known():
    scenes = scenes_module.clean_scenes(raw_scenes(), allowed=[])["scenes"]
    assert scenes[0]["pictures"] == [scenes_module.DEFAULT_PICTURE]


@pytest.mark.parametrize("bad", [None, [], {"scenes": "nope"}, raw_scenes(count=3),
                                 {"scenes": [{"heading": "", "say": SAY}] * 6},
                                 {"scenes": [{"heading": "Too short", "say": "Hi there."}] * 6}])
def test_clean_scenes_refuses_lessons_that_teach_too_little(bad):
    with pytest.raises(LessonInvalid):
        scenes_module.clean_scenes(bad, allowed=["sun"])


def test_clean_scenes_caps_length_and_drops_broken_questions():
    data = raw_scenes(count=12, checks=0)
    data["scenes"][0]["say"] = "word " * 400
    broken = [{"question": "Two options?", "options": ["a", "b"], "answer": 0},
              {"question": "Answer out of range?", "options": ["a", "b", "c"], "answer": 5},
              {"question": "Same options?", "options": ["a", "a", "b"], "answer": 0},
              {"question": "Answer not a number?", "options": ["a", "b", "c"], "answer": "0"},
              {"question": "Answer is True?", "options": ["a", "b", "c"], "answer": True},
              "not a dict",
              {"question": "Good?", "options": ["a", "b", "c"], "answer": 2}]
    for scene, item in zip(data["scenes"], broken):
        scene["check"] = item
    scenes = scenes_module.clean_scenes(data, allowed=["sun"])["scenes"]
    assert len(scenes) == scenes_module.MAX_SCENES
    assert len(scenes[0]["say"].split()) == scenes_module.MAX_WORDS
    assert [s["check"]["question"] for s in scenes if "check" in s] == ["Good?"]


# ---- experience_for ----

@pytest.mark.parametrize("profile, expected", [
    (None, "lively"), ({}, "lively"), ({"has_adhd": True}, "balanced"), ({"sensory_sensitive": True}, "balanced"),
    ({"has_autism": True, "experience": "lively"}, "lively"), ({"experience": "calm"}, "calm"),
    ({"experience": "loud"}, "lively"),
])
def test_experience_follows_the_adults_choice_then_the_needs(profile, expected):
    assert scenes_module.experience_for(profile) == expected


def test_generate_scenes_asks_the_ai_with_the_picture_list(monkeypatch):
    seen = {}

    def fake_checked(system, prompt, model, check, label, long_reply=False):
        seen["prompt"] = prompt
        return check(raw_scenes())
    monkeypatch.setattr(scenes_module, "_generate_checked", fake_checked)
    result = scenes_module.generate_scenes({"title": "Plants", "narration_script": "x"}, "unknown")
    assert "seedling" in seen["prompt"] and "upbeat" in seen["prompt"] and len(result["scenes"]) == 6


# ---- voice ----

def test_voice_is_cached_so_each_scene_is_spoken_once(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(voice, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(voice, "kokoro_ready", lambda: False)
    monkeypatch.setattr(voice, "_speak_edge", lambda text, speed: calls.append(text) or b"mp3")
    assert voice.speak(" Hello   there ") == b"mp3" and voice.speak("Hello there") == b"mp3"
    assert calls == ["Hello there"]


def test_two_requests_at_once_make_the_clip_only_once(monkeypatch, tmp_path):
    import threading
    import time
    calls = []

    def slow(text, speed):
        calls.append(text)
        time.sleep(0.2)
        return b"mp3"
    monkeypatch.setattr(voice, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(voice, "kokoro_ready", lambda: False)
    monkeypatch.setattr(voice, "_speak_edge", slow)
    threads = [threading.Thread(target=voice.speak, args=("Hello",)) for _ in range(3)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert calls == ["Hello"] and [f.suffix for f in tmp_path.iterdir()] == [".mp3"]


def test_a_waiting_student_goes_before_background_preparation(monkeypatch, tmp_path):
    # Regression: preparing the rest of the lesson kept the voice busy, so the scene on screen waited behind it.
    import threading
    import time
    made = []

    def slow(text, speed):
        time.sleep(0.15)
        made.append(text)
        return b"mp3"
    monkeypatch.setattr(voice, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(voice, "kokoro_ready", lambda: False)
    monkeypatch.setattr(voice, "_speak_edge", slow)
    later = threading.Thread(target=lambda: [voice.speak(f"Later {i}", background=True) for i in range(6)])
    later.start()
    time.sleep(0.05)                                   # background is making "Later 0"
    voice.speak("Now, please")
    later.join()
    assert made.index("Now, please") == 1               # straight after the clip already being made


def test_voice_falls_back_to_edge_when_kokoro_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(voice, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(voice, "kokoro_ready", lambda: True)
    monkeypatch.setattr(voice, "_speak_kokoro", lambda text, speed: (_ for _ in ()).throw(RuntimeError()))
    monkeypatch.setattr(voice, "_speak_edge", lambda text, speed: b"edge")
    assert voice.speak("Hi", speed=5) == b"edge"


def test_voice_refuses_empty_text():
    with pytest.raises(ValueError):
        voice.speak("   ")


# ---- routes ----

@pytest.fixture
def lesson(client, fake_ai, outbox, monkeypatch):
    signup(client, username="anna", email="anna@example.com")
    start_topic(client)
    made = []
    monkeypatch.setattr(app_module, "generate_scenes",
                        lambda chapter, experience: made.append(experience) or scenes_module.clean_scenes(
                            raw_scenes(), allowed=["seedling", "sun"]))
    spoken = []
    monkeypatch.setattr(app_module, "speak", lambda text, speed: spoken.append((text, speed)) or b"ID3audio")
    monkeypatch.setattr(app_module, "_prepare_voices", lambda scenes, speed: None)   # tested on its own below
    monkeypatch.setattr(app_module, "warm_voice", lambda: None)                      # no real voice model in tests
    return client, made, spoken


FIRST, SECOND = SAY.split(". ")[0] + ".", SAY.split(". ")[1]


def test_voices_are_prepared_sentence_by_sentence_in_order(monkeypatch):
    import threading
    spoken, done = [], threading.Event()
    monkeypatch.setattr(app_module, "speak", lambda text, speed, background: background and (
        spoken.append(text) or (len(spoken) == 5 and done.set())))
    scenes = scenes_module.clean_scenes(raw_scenes(count=4, checks=1), allowed=["sun"])["scenes"]
    app_module._prepare_voices(scenes, 1.0)
    assert done.wait(5) and spoken[:5] == [FIRST, SECOND, FIRST, SECOND, "Leaves catch the sunlight."]


@pytest.mark.parametrize("text, parts", [
    ("One two three four five. Six seven eight nine ten!", ["One two three four five.", "Six seven eight nine ten!"]),
    ("Hi there. One two three four five six.", ["Hi there. One two three four five six."]),       # short joins the next
    ("One two three four five six. Is it?", ["One two three four five six. Is it?"]),            # short last joins back
    ("No full stop at the end", ["No full stop at the end"]),
    ("", []),
])
def test_sentences(text, parts):
    assert scenes_module.sentences(text) == parts
    assert " ".join(parts).split() == text.split()                                               # no words lost


def test_scenes_come_with_their_sentences(lesson):
    client, _, _ = lesson
    scene = client.post("/api/scenes/1").get_json()["scenes"][0]
    assert scene["parts"] == [FIRST, SECOND]


def test_scene_audio_one_sentence_at_a_time(lesson):
    client, _, spoken = lesson
    client.post("/api/scenes/1")
    assert client.get("/api/scene-audio/1/0?s=1").status_code == 200 and spoken[-1][0] == SECOND
    assert client.get("/api/scene-audio/1/0?s=0").status_code == 200 and spoken[-1][0] == FIRST
    assert client.get("/api/scene-audio/1/0?s=2").status_code == 404
    assert client.get("/api/scene-audio/1/0?s=x").status_code == 404


def test_voice_model_warms_up_when_the_lesson_opens(lesson, monkeypatch):
    import threading
    client, _, _ = lesson
    warmed = threading.Event()
    monkeypatch.setattr(app_module, "warm_voice", warmed.set)
    client.get("/scenes/1")
    assert warmed.wait(5)
    monkeypatch.setattr(app_module, "warm_voice", lambda: (_ for _ in ()).throw(OSError()))
    assert client.get("/scenes/1").status_code == 200                                            # a failure is only logged


def test_webcam_shows_on_the_picture_lesson_only_when_allowed(lesson):
    client, _, _ = lesson
    assert "emotion-detector-container" not in client.get("/scenes/1").get_data(as_text=True)
    with client.session_transaction() as s:
        s["camera_allowed"] = True
    page = client.get("/scenes/1").get_data(as_text=True)
    assert "emotion-detector-container" in page and "emotion_detector.js" in page and "face-api.min.js" in page


def test_scene_page_loads_and_chapters_open_it(lesson):
    client, _, _ = lesson
    page = client.get("/scenes/1").get_data(as_text=True)
    assert 'data-experience="lively"' in page and "Start the lesson" in page
    assert "/scenes/${chapterId}" in client.get("/chapters").get_data(as_text=True)
    assert "Watch as a picture lesson" in client.get("/learn/1").get_data(as_text=True)


def test_neo_greets_the_student_on_the_main_pages(lesson):
    client, _, _ = lesson
    assert "I'm Neo" in client.get("/scenes/1").get_data(as_text=True)
    assert "Hi, I'm Neo!" in client.get("/dashboard").get_data(as_text=True)
    chapters = client.get("/chapters").get_data(as_text=True)
    assert 'id="neo-hello"' in chapters and "start with chapter 1" in chapters


def test_scenes_are_made_once_and_saved(lesson):
    client, made, _ = lesson
    first = client.post("/api/scenes/1").get_json()
    second = client.post("/api/scenes/1").get_json()
    assert made == ["lively"] and first == second and len(first["scenes"]) == 6


def test_scene_audio_reads_the_scene_and_the_explanation(lesson):
    client, _, spoken = lesson
    client.post("/api/scenes/1")
    reply = client.get("/api/scene-audio/1/0")
    assert reply.status_code == 200 and reply.mimetype == "audio/mpeg" and spoken[-1] == (SAY, 1.0)
    assert client.get("/api/scene-audio/1/1?part=why").status_code == 200
    assert spoken[-1][0] == "Leaves catch the sunlight."
    assert client.get("/api/scene-audio/1/0?part=why").status_code == 404      # scene 0 has no question
    assert client.get("/api/scene-audio/1/99").status_code == 404


def test_scene_audio_before_scenes_exist_is_404(lesson):
    client, _, _ = lesson
    assert client.get("/api/scene-audio/1/0").status_code == 404


def test_voice_failure_is_explained(lesson, monkeypatch):
    client, _, _ = lesson
    client.post("/api/scenes/1")
    monkeypatch.setattr(app_module, "speak", lambda text, speed: (_ for _ in ()).throw(OSError()))
    reply = client.get("/api/scene-audio/1/0")
    assert reply.status_code == 503 and "words are on the screen" in reply.get_json()["error"]


def test_scene_failure_offers_the_full_lesson(lesson, monkeypatch):
    client, _, _ = lesson
    monkeypatch.setattr(app_module, "generate_scenes", lambda c, e: (_ for _ in ()).throw(LessonInvalid("x")))
    reply = client.post("/api/scenes/1")
    assert reply.status_code == 502 and "full lesson" in reply.get_json()["error"]


def test_unknown_chapter(lesson):
    client, _, _ = lesson
    assert client.get("/scenes/9").headers["Location"].endswith("/chapters")
    assert client.post("/api/scenes/9").status_code == 404


def test_scene_pages_need_a_signed_in_learner(client):
    for method, url in (("get", "/scenes/1"), ("post", "/api/scenes/1"), ("get", "/api/scene-audio/1/0")):
        assert getattr(client, method)(url).status_code in (302, 401)


def test_calm_students_get_calm_scenes_and_a_slower_voice(lesson):
    client, made, spoken = lesson
    with client.session_transaction() as s:
        s["learning_profile"] = {**(s.get("learning_profile") or {}), "experience": "calm"}
    client.post("/api/scenes/1")
    client.get("/api/scene-audio/1/0")
    assert made == ["calm"] and spoken[-1][1] == 0.92
    assert app_module._scene_speed({"slow_processing": True}) == 0.85


# ---- profile form ----

def _profile_form(client, learner_id, **extra):
    return client.post("/parent-form", data={"learner_id": learner_id, "student_name": "Kid", **extra})


def test_profile_form_saves_the_experience_choice(client, outbox):
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    client.post("/students/new", data={"name": "Kid", "date_of_birth": dob_for_age(10), "confirm_guardian": "yes"})
    kid = learner_row(name="Kid")
    _profile_form(client, kid["id"], experience="calm")
    assert json.loads(learner_row(name="Kid")["profile_json"])["experience"] == "calm"
    _profile_form(client, kid["id"], experience="shouty")
    assert "experience" not in json.loads(learner_row(name="Kid")["profile_json"])
    page = client.get(f"/parent-form?learner_id={kid['id']}").get_data(as_text=True)
    assert 'name="experience" value="lively"' in page


# ---- real browser ----

@pytest.fixture
def scene_browser(lesson):
    pytest.importorskip("playwright.sync_api")
    import threading
    from playwright import sync_api
    from werkzeug.serving import make_server
    client, _, _ = lesson
    server = make_server("127.0.0.1", 0, app_module.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_api.sync_playwright() as p:
            try:
                browser = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
            except Exception as error:
                pytest.skip(f"No Playwright browser: {type(error).__name__}")
            context = browser.new_context(viewport={"width": 360, "height": 740}, has_touch=True)
            context.add_cookies([{"name": "session", "value": client.get_cookie("session").value, "domain": "127.0.0.1", "path": "/"}])
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            yield page, f"http://127.0.0.1:{server.server_port}/scenes/1", errors
            browser.close()
    finally:
        server.shutdown()


def silent_wav(seconds):
    import io
    import wave
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * int(8000 * seconds))
    return out.getvalue()


def test_scenes_move_on_when_the_voice_ends_and_stop_at_the_question(scene_browser, monkeypatch):
    page, url, errors = scene_browser
    monkeypatch.setattr(app_module, "speak", lambda text, speed: silent_wav(1))
    page.goto(url)
    page.get_by_role("button", name="Start the lesson").click()
    page.wait_for_function("document.querySelector('#scene-heading').textContent === 'Idea 1'")   # by itself
    page.wait_for_selector("#scene-check:not([hidden])")
    page.get_by_role("button", name="Leaves").click()
    assert "that’s right" in page.inner_text("#check-feedback") and not errors


def test_pressing_next_quickly_does_not_say_the_voice_is_broken(scene_browser, monkeypatch):
    import time
    page, url, errors = scene_browser
    monkeypatch.setattr(app_module, "speak", lambda text, speed: time.sleep(0.6) or silent_wav(5))
    page.goto(url)
    page.get_by_role("button", name="Start the lesson").click()
    assert "Getting the voice ready" in page.inner_text("#scene-voice-note")
    page.get_by_role("button", name="Next").click()
    page.wait_for_timeout(200)
    assert "isn't working" not in page.inner_text("#scene-view")
    page.wait_for_selector("#scene-voice-note", state="hidden")                 # playing now
    assert page.inner_text("#scene-heading") == "Idea 1" and not errors


def test_words_wait_for_the_voice_so_both_start_together(scene_browser, monkeypatch):
    # Owner's report: the words showed first and the voice came later, so students read ahead and skipped on.
    import time
    page, url, errors = scene_browser
    monkeypatch.setattr(app_module, "speak", lambda text, speed: time.sleep(0.8) or silent_wav(2))
    page.goto(url)
    page.get_by_role("button", name="Start the lesson").click()
    assert "is-waiting" in page.get_attribute("#scene-caption", "class")
    page.wait_for_selector("#scene-voice-note", state="hidden")                 # the voice is playing
    assert "is-waiting" not in page.get_attribute("#scene-caption", "class") and not errors


def test_words_show_anyway_when_the_voice_is_slow(scene_browser, monkeypatch):
    import time
    page, url, errors = scene_browser
    monkeypatch.setattr(app_module, "speak", lambda text, speed: time.sleep(6) or silent_wav(1))
    page.goto(url)
    page.get_by_role("button", name="Start the lesson").click()
    page.wait_for_function("!document.querySelector('#scene-caption').classList.contains('is-waiting')", timeout=6000)
    assert "Start reading" in page.inner_text("#scene-voice-note") and not errors


def test_neo_walks_to_each_picture_and_the_stage_plays_the_script(scene_browser, monkeypatch):
    page, url, errors = scene_browser
    monkeypatch.setattr(app_module, "speak", lambda text, speed: silent_wav(1.5))
    page.goto(url)
    assert page.get_attribute("#start-owl", "aria-hidden") == "true"                # decoration only
    page.get_by_role("button", name="Start the lesson").click()
    assert page.get_attribute("#scene-set", "data-bg") == "meadow"
    assert "is-walking" in page.get_attribute("#stage-owl", "class")                  # walks on to the first picture
    later = "document.querySelectorAll('#scene-pictures .set-item')[1].classList.contains('is-later')"
    # Sentence 1's move from the script: the seedling glows and grows, gets a label, and an arrow points to the sun
    # (which appears with it).
    assert page.locator(".set-item.is-focus.do-grow .set-label").inner_text() == "Plants"
    assert page.locator("#set-arrows .set-arrow").count() == 1 and not page.evaluate(later)
    page.wait_for_function("document.querySelector('#stage-owl').classList.contains('is-pointing')")
    spot = """() => { const n = document.getElementById('stage-owl').getBoundingClientRect();
        const p = document.querySelector('.set-item.is-focus img').getBoundingClientRect();
        return [n.right <= p.left + 20 || n.left >= p.right - 20, Math.abs(n.bottom - p.bottom) < 400,
                document.getElementById('stage-owl').dataset.facing]; }"""
    beside, _, facing = page.evaluate(spot)
    assert beside and facing == "right"                                               # stands beside it, facing it
    page.wait_for_function("document.querySelector('#stage-owl').classList.contains('is-talking')")
    # Sentence 2 has no move in the script: the next picture gets the focus and Neo walks over.
    page.wait_for_function("document.querySelectorAll('.set-item')[1].classList.contains('is-focus')", timeout=6000)
    assert page.evaluate("getComputedStyle(document.getElementById('set-world')).transform") != "none"   # camera
    page.get_by_role("button", name="Pause").click()
    assert "is-paused" in page.get_attribute(".scenes-page", "class")
    assert "is-talking" not in page.get_attribute("#stage-owl", "class") and not errors


def test_neo_is_3d_and_acts_out_the_moods(scene_browser, monkeypatch):
    page, url, errors = scene_browser
    monkeypatch.setattr(app_module, "speak", lambda text, speed: silent_wav(1.5))
    page.goto(url)
    if not page.evaluate("!!document.createElement('canvas').getContext('webgl')"):
        pytest.skip("This browser has no WebGL; the flat Neo is shown instead")
    page.wait_for_function("document.documentElement.classList.contains('has-neo-3d')")
    assert page.is_visible("#start-owl canvas") and page.is_hidden("#start-owl svg")
    assert page.get_attribute("#start-owl canvas", "aria-hidden") == "true"
    page.get_by_role("button", name="Start the lesson").click()
    assert page.is_visible("#stage-owl canvas") and "is-walking" in page.get_attribute("#stage-owl", "class")
    # The canvas is really drawn: some pixels are not transparent (read in the same frame it was drawn).
    page.wait_for_timeout(300)
    drawn = page.evaluate("""() => new Promise((done) => requestAnimationFrame(() => {
        const c = document.querySelector('#stage-owl canvas');
        const copy = document.createElement('canvas'); copy.width = c.width; copy.height = c.height;
        const g = copy.getContext('2d'); g.drawImage(c, 0, 0);
        const d = g.getImageData(0, 0, c.width, c.height).data; let n = 0;
        for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++; done(n); }))""")
    assert drawn > 500 and not errors


def test_less_movement_keeps_the_flat_neo(scene_browser):
    page, url, errors = scene_browser
    page.emulate_media(reduced_motion="reduce")
    page.goto(url)
    page.wait_for_selector("#scene-begin:visible")
    page.wait_for_timeout(300)
    assert not page.evaluate("document.documentElement.classList.contains('has-neo-3d')")
    assert page.locator(".owl canvas").count() == 0 and page.is_visible("#start-owl svg") and not errors


def test_owl_steps_in_when_the_student_drifts_off(scene_browser, monkeypatch):
    page, url, errors = scene_browser
    monkeypatch.setattr(app_module, "speak", lambda text, speed: silent_wav(3))
    page.goto(url)
    page.get_by_role("button", name="Start the lesson").click()
    page.evaluate("neuroNudge('bored')")                                              # scene 1 has no question
    assert "Still with me" in page.inner_text("#stage-say")
    assert page.get_attribute("#scene-play", "aria-pressed") == "true"                # paused
    page.evaluate("neuroNudge('bored')")                                              # once a scene only
    page.get_by_role("button", name="Play", exact=True).click()
    assert page.is_hidden("#stage-say")
    page.get_by_role("button", name="Next").click()                                   # scene 2 has a question
    page.evaluate("neuroNudge('distracted')")
    assert "Still with me? Quick question!" in page.inner_text("#check-intro")
    # Regression: on a phone the top bar covered the owl and the question.
    assert page.evaluate("""() => { const r = document.getElementById('check-question').getBoundingClientRect();
        return document.elementFromPoint(r.left + 10, r.top + 5)?.id === 'check-question'; }""")
    page.get_by_role("button", name="Leaves").click()
    page.get_by_role("button", name="Back to the scene").click()                      # the scene goes on
    assert page.is_visible("#scene-view") and page.inner_text("#scene-heading") == "Idea 1"
    page.get_by_role("button", name="Next").click()                                   # already answered: moves on
    assert page.inner_text("#scene-heading") == "Idea 2" and not errors


def test_owl_only_reassures_a_stressed_student(scene_browser, monkeypatch):
    page, url, errors = scene_browser
    monkeypatch.setattr(app_module, "speak", lambda text, speed: silent_wav(3))
    page.goto(url)
    page.get_by_role("button", name="Start the lesson").click()
    page.evaluate("neuroNudge('anxious')")
    assert "no rush" in page.inner_text("#stage-say")
    assert page.get_attribute("#scene-play", "aria-pressed") == "false" and not errors   # nothing stops


def test_calm_owl_does_not_walk(scene_browser, lesson):
    client, _, _ = lesson
    page, url, errors = scene_browser
    with client.session_transaction() as s:
        s["learning_profile"] = {**(s.get("learning_profile") or {}), "experience": "calm"}
    page.context.clear_cookies()
    page.context.add_cookies([{"name": "session", "value": client.get_cookie("session").value, "domain": "127.0.0.1", "path": "/"}])
    page.goto(url)
    page.get_by_role("button", name="Start the lesson").click()
    assert "is-walking" not in page.get_attribute("#stage-owl", "class")
    assert "is-pointing" in page.get_attribute("#stage-owl", "class")                 # already beside the picture
    assert page.evaluate("getComputedStyle(document.getElementById('set-world')).transform") == "none" and not errors


def test_picture_lesson_in_a_real_browser(scene_browser):
    from test_game_browser import fits_phone
    page, url, errors = scene_browser
    page.goto(url)
    page.get_by_role("button", name="Start the lesson").click()
    # Regression: layout styles once overrode "hidden", so every panel showed at once.
    visible = page.evaluate("""['scene-loading','scene-error','scene-start','scene-view','scene-check','scene-done']
        .filter(id => getComputedStyle(document.getElementById(id)).display !== 'none')""")
    assert visible == ["scene-view"] and page.is_visible("#scene-controls")
    assert page.inner_text("#scene-heading") == "Idea 0" and page.locator("#scene-pictures .set-item img").count() == 2
    assert page.locator("#scene-caption .w").count() == len(SAY.split())
    page.wait_for_function("document.querySelector('#scene-voice-note').textContent.includes(\"isn't working\")")
    page.get_by_role("button", name="Next").click()           # scene 2
    page.get_by_role("button", name="Next").click()           # its question
    page.wait_for_selector("#scene-check:not([hidden])")
    assert not page.is_visible("#scene-controls") and not page.is_visible("#scene-view")
    page.get_by_role("button", name="Rocks").click()
    assert "Not quite" in page.inner_text("#check-feedback")
    page.get_by_role("button", name="Next scene").click()
    assert page.inner_text("#scene-heading") == "Idea 2"
    assert fits_phone(page) and not errors
