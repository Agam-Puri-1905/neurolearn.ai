"""Checks on AI output and quiz grading (critical logic: every branch tested)."""
import pytest

from utils.lesson_checks import (LessonInvalid, clean_chapter, clean_quiz, clean_syllabus, grade_quiz,
                                 true_false_from_quiz, xp_for_score)

WORDS = " ".join(["plants"] * 120)
QUESTION = {"question": "What do leaves make?", "options": ["Food", "Rocks", "Air", "Sand"], "correct": 0,
            "explanation": "Leaves make food."}


# --- syllabus ---

def test_syllabus_keeps_good_chapters_and_renumbers_them():
    result = clean_syllabus({"topic_title": " Plants ", "subject_domain": "Biology", "chapters": [
        {"id": 7, "title": "Leaves", "key_concepts": ["light", "", 3, "water"], "estimated_minutes": 8,
         "difficulty": "advanced", "content_slice": "Leaves catch light."},
        {"id": 7, "title": "   "},            # blank title: dropped
        "not a chapter",                       # wrong type: dropped
        {"id": "x", "title": "Roots", "difficulty": "very hard", "estimated_minutes": "ten"},
    ]})
    assert result["topic_title"] == "Plants" and result["total_chapters"] == 2
    leaves, roots = result["chapters"]
    assert (leaves["id"], roots["id"]) == (1, 2)
    assert leaves["key_concepts"] == ["light", "water"] and leaves["estimated_minutes"] == 8
    assert roots["difficulty"] == "beginner" and roots["estimated_minutes"] == 5 and roots["content_slice"] == ""
    assert result["overall_difficulty"] == "advanced"


def test_syllabus_fills_missing_titles_and_caps_length():
    result = clean_syllabus({"chapters": [{"title": f"Part {n}"} for n in range(20)]})
    assert result["topic_title"] == "Part 0" and result["subject_domain"] == "General"
    assert len(result["chapters"]) == 12


@pytest.mark.parametrize("bad", [None, [], "text", {}, {"chapters": None}, {"chapters": [{"title": ""}]}])
def test_unusable_syllabus_is_rejected(bad):
    with pytest.raises(LessonInvalid):
        clean_syllabus(bad)


# --- quiz ---

@pytest.mark.parametrize("marked, expected", [(2, 2), ("2", 2), ("c", 2), ("Air", 2), (" B ", 1)])
def test_answer_marked_in_any_common_form(marked, expected):
    assert clean_quiz([{**QUESTION, "correct": marked}])[0]["correct"] == expected


@pytest.mark.parametrize("bad", [
    {**QUESTION, "correct": 4},
    {**QUESTION, "correct": -1},
    {**QUESTION, "correct": True},
    {**QUESTION, "correct": "Z"},
    {**QUESTION, "correct": None},
    {**QUESTION, "options": ["Only one"]},
    {**QUESTION, "options": ["Same", "Same"]},
    {**QUESTION, "options": "Food, Rocks"},
    {**QUESTION, "question": ""},
    "a string",
])
def test_broken_questions_are_dropped(bad):
    assert clean_quiz([bad]) == []


def test_quiz_defaults_and_limits():
    q = clean_quiz([{**QUESTION, "difficulty": "impossible", "explanation": None}] * 15)
    assert len(q) == 10
    assert q[0]["difficulty"] == "medium" and q[0]["explanation"] == "" and q[0]["concept_tag"] == "Concept"
    assert clean_quiz("nope") == []


# --- chapter ---

def chapter(**changes):
    return {"narration_script": WORDS, "quiz_questions": [QUESTION], "game_items": [], **changes}


@pytest.mark.parametrize("game_type, item", [
    ("true_false_blitz", {"statement": "Leaves make food.", "answer": True}),
    ("concept_connect", {"id": "c1", "left": "Leaf", "right": "Makes food"}),
    ("sequence_sort", {"id": "s1", "text": "Light arrives", "correct_position": 1}),
    ("label_match", {"id": "zone1", "label": "Roots"}),
    ("code_drop", {"question": "Print hi", "expected_code": "print('hi')", "choices": ["print('hi')", "echo hi"]}),
])
def test_good_game_items_are_kept(game_type, item):
    result = clean_chapter(chapter(game_items=[item, {"junk": 1}]), game_type)
    assert result["game_type"] == game_type and result["game_items"] == [item]


@pytest.mark.parametrize("game_type, item", [
    ("true_false_blitz", {"statement": "Leaves make food.", "answer": "yes"}),
    ("concept_connect", {"id": "c1", "left": "Leaf"}),
    ("sequence_sort", {"text": "Light", "correct_position": "first"}),
    ("label_match", {"label": ""}),
    ("code_drop", {"question": "Print hi", "expected_code": "print('hi')", "choices": ["echo hi"]}),
    ("unknown_game", {"statement": "x", "answer": True}),
    ("true_false_blitz", "not an item"),
])
def test_bad_game_falls_back_to_true_false_from_the_quiz(game_type, item):
    result = clean_chapter(chapter(game_items=[item]), game_type)
    assert result["game_type"] == "true_false_blitz"
    assert result["game_items"] == true_false_from_quiz(result["quiz_questions"])


def test_game_items_not_a_list():
    assert clean_chapter(chapter(game_items="oops"), "true_false_blitz")["game_type"] == "true_false_blitz"


def test_true_false_from_quiz_makes_one_true_and_one_false_statement():
    true_item, false_item = true_false_from_quiz(clean_quiz([QUESTION]))
    assert true_item == {"statement": "What do leaves make? Answer: Food", "answer": True, "explanation": "Leaves make food."}
    assert false_item["statement"].endswith("Answer: Rocks") and false_item["answer"] is False
    assert false_item["explanation"].startswith("The answer is Food.")


def test_chapter_defaults():
    result = clean_chapter(chapter(key_concepts="x", game_title="", xp_reward=99999), "true_false_blitz")
    assert result["key_concepts"] == [] and result["game_title"] == "Quick check" and result["xp_reward"] == 250


@pytest.mark.parametrize("bad", [
    None,
    chapter(narration_script=""),
    chapter(narration_script="Too short."),
    chapter(narration_script=["a list"]),
    chapter(quiz_questions=[]),
    chapter(quiz_questions=[{"question": "No options"}]),
])
def test_unusable_chapter_is_rejected(bad):
    with pytest.raises(LessonInvalid):
        clean_chapter(bad, "true_false_blitz")


# --- grading ---

QUIZ = clean_quiz([QUESTION, {**QUESTION, "correct": 1}, {**QUESTION, "correct": 2}, {**QUESTION, "correct": 3}])


@pytest.mark.parametrize("answers, score", [
    ([0, 1, 2, 3], 100),
    ([0, 1, 0, 0], 50),
    ([0], 25),                   # unanswered questions count as wrong
    ([-1, -1, -1, -1], 0),
    ([0, 1, 2, 3, 0, 0], 100),   # extra answers are ignored
    ([True, 1, 2, 3], 75),       # true is not the same as option 1
    (["0", 1, 2, 3], 75),        # answers must be numbers
    ("all correct", 0),
    (None, 0),
])
def test_grading(answers, score):
    assert grade_quiz(QUIZ, answers) == score


def test_grading_with_no_questions():
    assert grade_quiz([], [0]) == 0


@pytest.mark.parametrize("score, xp", [(100, 350), (90, 350), (89, 300), (70, 300), (69, 250), (50, 250),
                                       (40, 100), (0, 50)])
def test_xp_for_score(score, xp):
    assert xp_for_score(score) == xp
