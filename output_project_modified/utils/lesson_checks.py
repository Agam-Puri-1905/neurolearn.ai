"""Checks on what the AI returns, and quiz grading.

The AI sometimes returns broken or half-finished JSON. Everything a student sees
passes through here first: bad parts are dropped, and if too little is left the
lesson is rejected so it can be retried instead of showing a broken page.
"""

MAX_CHAPTERS = 12
MIN_NARRATION_WORDS = 100
GOOD_NARRATION_WORDS = 400


class LessonInvalid(ValueError):
    """The AI output can't be used. The message says why (no student data in it)."""


def _text(value, limit=2000):
    return value.strip()[:limit] if isinstance(value, str) and value.strip() else None


def _text_list(value, limit=10):
    return [t for t in (_text(v, 200) for v in value) if t][:limit] if isinstance(value, list) else []


def clean_syllabus(data):
    if not isinstance(data, dict):
        raise LessonInvalid("syllabus is not an object")
    chapters = []
    for chapter in data.get("chapters") or []:
        title = _text(chapter.get("title"), 200) if isinstance(chapter, dict) else None
        if not title:
            continue
        chapters.append({
            "id": len(chapters) + 1,  # the AI's own ids are sometimes repeated or not numbers
            "title": title,
            "subtitle": _text(chapter.get("subtitle"), 300) or "",
            "key_concepts": _text_list(chapter.get("key_concepts")),
            "estimated_minutes": chapter.get("estimated_minutes") if isinstance(chapter.get("estimated_minutes"), int) else 5,
            "difficulty": chapter.get("difficulty") if chapter.get("difficulty") in ("beginner", "intermediate", "advanced") else "beginner",
            "content_slice": _text(chapter.get("content_slice"), 5000) or "",
        })
        if len(chapters) == MAX_CHAPTERS:
            break
    if not chapters:
        raise LessonInvalid("syllabus has no usable chapters")
    return {
        "topic_title": _text(data.get("topic_title"), 200) or chapters[0]["title"],
        "subject_domain": _text(data.get("subject_domain"), 100) or "General",
        "total_chapters": len(chapters),
        "overall_difficulty": chapters[0]["difficulty"],
        "chapters": chapters,
    }


def _correct_index(value, options):
    """The AI marks the right answer as 2, "2", "C" or the option text. Returns an index or None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip()
        if value.isdigit():
            value = int(value)
        elif len(value) == 1 and value.upper() in "ABCDEF":
            value = "ABCDEF".index(value.upper())
        elif value in options:
            value = options.index(value)
    return value if isinstance(value, int) and 0 <= value < len(options) else None


def clean_quiz(questions):
    cleaned = []
    for q in questions if isinstance(questions, list) else []:
        if not isinstance(q, dict):
            continue
        question = _text(q.get("question"), 500)
        options = _text_list(q.get("options"), 6)
        correct = _correct_index(q.get("correct"), options)
        if not question or len(options) < 2 or len(set(options)) != len(options) or correct is None:
            continue
        cleaned.append({
            "question": question, "options": options, "correct": correct,
            "explanation": _text(q.get("explanation"), 500) or "",
            "difficulty": q.get("difficulty") if q.get("difficulty") in ("easy", "medium", "hard") else "medium",
            "concept_tag": _text(q.get("concept_tag"), 100) or "Concept",
        })
    return cleaned[:10]


def _game_item_ok(game_type, item):
    if not isinstance(item, dict):
        return False
    if game_type == "true_false_blitz":
        return bool(_text(item.get("statement"))) and isinstance(item.get("answer"), bool)
    if game_type == "concept_connect":
        return all(_text(item.get(k)) for k in ("id", "left", "right"))
    if game_type == "sequence_sort":
        return bool(_text(item.get("text"))) and isinstance(item.get("correct_position"), int)
    if game_type == "label_match":
        return bool(_text(item.get("label"))) and bool(_text(item.get("correct_zone") or item.get("id")))
    if game_type == "code_drop":
        return bool(_text(item.get("question"))) and bool(_text(item.get("expected_code"))) \
            and item.get("expected_code") in _text_list(item.get("choices"))
    return False


def true_false_from_quiz(quiz):
    """A game built from the lesson's own quiz, used when the AI's game is unusable."""
    items = []
    for q in quiz:
        right = q["options"][q["correct"]]
        wrong = next(o for i, o in enumerate(q["options"]) if i != q["correct"])
        items.append({"statement": f"{q['question']} Answer: {right}", "answer": True, "explanation": q["explanation"]})
        items.append({"statement": f"{q['question']} Answer: {wrong}", "answer": False,
                      "explanation": f"The answer is {right}. {q['explanation']}".strip()})
    return items


def clean_chapter(data, game_type):
    if not isinstance(data, dict):
        raise LessonInvalid("chapter is not an object")
    narration = _text(data.get("narration_script"), 60000)
    if not narration or len(narration.split()) < MIN_NARRATION_WORDS:
        raise LessonInvalid("lesson text is missing or too short")
    quiz = clean_quiz(data.get("quiz_questions"))
    if not quiz:
        raise LessonInvalid("no usable quiz questions")

    data["narration_script"] = narration
    data["quiz_questions"] = quiz
    data["key_concepts"] = _text_list(data.get("key_concepts"))
    items = [i for i in data.get("game_items") or [] if _game_item_ok(game_type, i)] \
        if isinstance(data.get("game_items"), list) else []
    if items:
        data["game_type"], data["game_items"] = game_type, items
    else:
        data["game_type"], data["game_items"] = "true_false_blitz", true_false_from_quiz(quiz)
    for key, fallback in (("game_title", "Quick check"), ("game_instruction", "Decide if each sentence is true or false."),
                          ("badge_name", "Learner"), ("improvement_tip", "")):
        data[key] = _text(data.get(key), 300) or fallback
    data["xp_reward"] = 250
    return data


def grade_quiz(questions, answers):
    """Percentage of questions answered correctly. answers[i] is the chosen option index, or -1 for none."""
    if not questions:
        return 0
    if not isinstance(answers, list):
        answers = []
    right = sum(1 for i, q in enumerate(questions)
                if i < len(answers) and not isinstance(answers[i], bool) and answers[i] == q["correct"])
    return round(right * 100 / len(questions))


def xp_for_score(score):
    if score >= 90:
        return 350
    if score >= 70:
        return 300
    if score >= 50:
        return 250
    return max(50, round(250 * score / 100))
