"""The learning profile form opens with the saved answers, so saving again doesn't wipe them."""
import json

import pytest

from helpers import dob_for_age, learner_row, signup


@pytest.fixture
def kabir(client, outbox):
    signup(client, role="parent", age=40, username="asha", email="asha@example.com")
    client.post("/students/new", data={"name": "Kabir", "date_of_birth": dob_for_age(10), "confirm_guardian": "yes"})
    return learner_row(name="Kabir")


def saved_answers(page):
    marker = "const saved = "
    start = page.index(marker) + len(marker)
    return json.loads(page[start:page.index(";\n", start)])


ANSWERS = {"learner_id": None, "gender": "female", "home_language": "hi", "focus_type": "adhd_mild",
           "processing_speed": "noticeable", "session_length": "15", "working_memory": "mild",
           "confidence_level": "2", "parent_notes": "Likes cricket examples",
           "needs": ["dyslexia_decoding", "anxiety_tests"], "special_interests": ["space"],
           "special_interest_other": "trains"}


def test_new_profile_form_starts_empty(client, kabir):
    page = client.get(f"/parent-form?learner_id={kabir['id']}").get_data(as_text=True)
    assert saved_answers(page) == {}


def test_saved_answers_come_back_when_editing(client, kabir):
    client.post("/parent-form", data={**ANSWERS, "learner_id": kabir["id"]})
    page = client.get(f"/parent-form?learner_id={kabir['id']}").get_data(as_text=True)
    answers = saved_answers(page)
    assert answers["focus_type"] == "adhd_mild" and answers["session_length"] == "15"
    assert answers["needs"] == ["dyslexia_decoding", "anxiety_tests"]
    assert answers["special_interests"] == ["space"] and answers["special_interest_other"] == "trains" and answers["parent_notes"] == "Likes cricket examples"
    profile = json.loads(learner_row(name="Kabir")["profile_json"])
    assert profile["has_dyslexia"] and profile["has_anxiety"] and profile["has_adhd"]


def test_saving_again_keeps_what_was_not_changed(client, kabir):
    client.post("/parent-form", data={**ANSWERS, "learner_id": kabir["id"]})
    answers = saved_answers(client.get(f"/parent-form?learner_id={kabir['id']}").get_data(as_text=True))
    # The browser sends back the pre-filled answers with one change.
    client.post("/parent-form", data={**answers, "parent_notes": "Now likes football", "learner_id": kabir["id"]})
    profile = json.loads(learner_row(name="Kabir")["profile_json"])
    assert profile["has_dyslexia"] and profile["adhd_subtype"] == "adhd_mild" and profile["parent_notes"] == "Now likes football"


def test_profiles_saved_before_this_change_are_rebuilt(client, kabir):
    from db import get_db
    old = {"has_adhd": True, "adhd_subtype": "adhd_severe", "dyslexia_tracking": True, "has_dyslexia": True,
           "processing_speed_raw": "slight", "session_length_pref": 20, "confidence_raw": 4, "parent_notes": "x"}
    with client.application.app_context():
        db = get_db()
        db.execute("UPDATE learners SET profile_json = ? WHERE id = ?", (json.dumps(old), kabir["id"]))
        db.commit()
    answers = saved_answers(client.get(f"/parent-form?learner_id={kabir['id']}").get_data(as_text=True))
    assert answers["focus_type"] == "adhd_severe" and answers["needs"] == ["dyslexia_tracking"]
    assert answers["session_length"] == "20" and answers["confidence_level"] == "4"


def test_saved_notes_cannot_break_out_of_the_page(client, kabir):
    client.post("/parent-form", data={**ANSWERS, "parent_notes": "</script><script>alert(1)</script>",
                                      "learner_id": kabir["id"]})
    page = client.get(f"/parent-form?learner_id={kabir['id']}").get_data(as_text=True)
    assert "</script><script>alert(1)" not in page


def test_students_page_offers_edit_once_a_profile_exists(client, kabir):
    assert "Fill in learning profile" in client.get("/students").get_data(as_text=True)
    client.post("/parent-form", data={**ANSWERS, "learner_id": kabir["id"]})
    assert "Edit learning profile" in client.get("/students").get_data(as_text=True)
