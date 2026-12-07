"""Study Battle: an honest quiz against a bot. The server marks answers; no webcam; only real topics."""
import pytest

import app as app_module
from helpers import signup


@pytest.fixture
def anna(client, outbox):
    signup(client, username="anna", email="anna@example.com")
    app_module._rooms.clear()
    return client


def start(client, topic="photosynthesis"):
    return client.post("/api/battle/create-room", json={"topic": topic})


def quiz_rounds(game):
    """Indexes of the rounds with a question, including the final one."""
    rounds = game["curriculum"]["rounds"]
    return [i for i, r in enumerate(rounds) if r["type"] == "quiz"] + [len(rounds)]


def test_lobby_offers_only_topics_with_real_questions(anna):
    page = anna.get("/study-battle").get_data(as_text=True)
    for name in ("Photosynthesis", "Fractions", "World War 2", "Solar System", "Human Body"):
        assert name in page
    assert 'type="radio" name="battle-topic"' in page


@pytest.mark.parametrize("topic", ["Quantum physics", "", None, 5, "default"])
def test_unknown_topics_are_refused(anna, topic):
    reply = start(anna, topic)
    assert reply.status_code == 400 and "topic" in reply.get_json()["error"].lower()


def test_page_has_no_webcam_or_pretend_video_call(anna):
    page = anna.get("/study-battle").get_data(as_text=True).lower()
    for gone in ("getusermedia", "<video", "study meet", "screen share", "simulat"):
        assert gone not in page
    script = anna.get("/static/js/study_battle.js").get_data(as_text=True)
    assert "getUserMedia" not in script


def test_answers_are_not_sent_to_the_browser_before_answering(anna):
    game = start(anna).get_json()
    rounds = game["curriculum"]["rounds"] + [game["curriculum"]["finalChallenge"]]
    assert all("correctAnswer" not in r and "explanation" not in r for r in rounds)


def test_the_server_marks_answers(anna):
    game = start(anna).get_json()
    first, *_, final = quiz_rounds(game)
    code = game["roomCode"]
    right = anna.post(f"/api/battle/answer/{code}", json={"roundIndex": first, "answer": "C"}).get_json()
    assert right["correct"] is True and right["earned"] == 100 and right["correctAnswer"] == "C"
    assert right["explanation"] and right["playerScore"] == 100
    wrong = anna.post(f"/api/battle/answer/{code}", json={"roundIndex": final, "answer": "A"}).get_json()
    assert wrong["correct"] is False and wrong["earned"] == 0 and wrong["correctAnswer"] == "C"


def test_points_sent_by_the_browser_are_ignored(anna):
    game = start(anna).get_json()
    first = quiz_rounds(game)[0]
    reply = anna.post(f"/api/battle/answer/{game['roomCode']}",
                      json={"roundIndex": first, "answer": "A", "earnedPoints": 9999}).get_json()
    assert reply["playerScore"] == 0


def test_each_question_counts_once(anna):
    game = start(anna).get_json()
    first = quiz_rounds(game)[0]
    url = f"/api/battle/answer/{game['roomCode']}"
    anna.post(url, json={"roundIndex": first, "answer": "C"})
    again = anna.post(url, json={"roundIndex": first, "answer": "C"})
    assert again.status_code == 409 and anna.get(f"/api/battle/state/{game['roomCode']}").get_json()["playerScore"] == 100


@pytest.mark.parametrize("body", [{"roundIndex": 0, "answer": "C"}, {"roundIndex": 99, "answer": "C"},
                                  {"roundIndex": "x", "answer": "C"}, {"roundIndex": 1, "answer": "Z"}, {}])
def test_answers_to_rounds_without_a_question_are_refused(anna, body):
    game = start(anna).get_json()   # round 0 is a reading round, not a question
    assert anna.post(f"/api/battle/answer/{game['roomCode']}", json=body).status_code == 400


def test_a_student_cannot_open_someone_elses_game(client, outbox):
    signup(client, username="anna", email="anna@example.com")
    code = start(client).get_json()["roomCode"]
    client.get("/logout")
    signup(client, username="bina", email="bina@example.com")
    assert client.get(f"/api/battle/state/{code}").status_code == 404
    assert client.post(f"/api/battle/answer/{code}", json={"roundIndex": 1, "answer": "C"}).status_code == 404


def test_bot_answers_after_thinking(anna, monkeypatch):
    game = start(anna).get_json()
    code, first = game["roomCode"], quiz_rounds(game)[0]
    anna.post("/api/battle/start-round", json={"roomCode": code, "roundIndex": first})
    room = app_module._rooms[code]
    entry = next(p for p in room["botPlan"] if p["round_index"] == first)
    entry["correct"] = True
    real_time = app_module.time.time
    monkeypatch.setattr(app_module.time, "time", lambda: real_time() + entry["think_seconds"] + 1)
    state = anna.get(f"/api/battle/state/{code}").get_json()
    assert state["botScore"] == 100 and state["botRound"] == first + 1


def test_old_games_are_cleared(anna, monkeypatch):
    code = start(anna).get_json()["roomCode"]
    app_module._rooms[code]["createdAt"] -= 3 * 60 * 60
    start(anna)
    assert code not in app_module._rooms


@pytest.mark.parametrize("profile, timed", [({}, "true"), ({"has_adhd": True}, "false"), ({"has_anxiety": True}, "false")])
def test_timer_only_for_students_without_learning_needs(anna, profile, timed):
    with anna.session_transaction() as s:
        s["learning_profile"] = profile
    assert f"timed: {timed}" in anna.get("/study-battle").get_data(as_text=True)
