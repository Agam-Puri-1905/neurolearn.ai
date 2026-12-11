"""Turn a chapter's lesson into short illustrated scenes with a tap question after every two scenes.

Research behind the shape: engagement with lesson videos drops after about 6 minutes, and short pieces with
something to do hold attention best (Guo, Kim & Rubin 2014). So: 6 to 8 scenes of about 30-60 seconds each.
"""
import pathlib
import re

from utils.ai_processor import _generate_checked, model_setting
from utils.lesson_checks import LessonInvalid

PICTURE_DIR = pathlib.Path(__file__).resolve().parent.parent / "static" / "vendor" / "fluent-emoji"
MIN_SCENES, MAX_SCENES = 4, 8
MAX_WORDS = 110
EXPERIENCES = ("lively", "balanced", "calm")
DEFAULT_PICTURE = "light_bulb"
NEED_FLAGS = ("has_adhd", "has_dyslexia", "has_dysgraphia", "has_dyscalculia", "has_autism", "has_anxiety",
              "sensory_sensitive", "slow_processing", "working_memory")


def experience_for(profile):
    """Lively, balanced or calm. The parent or teacher's choice wins; otherwise balanced if any need is listed."""
    profile = profile or {}
    chosen = profile.get("experience")
    if chosen in EXPERIENCES:
        return chosen
    return "balanced" if any(profile.get(flag) for flag in NEED_FLAGS) else "lively"


def picture_names():
    return sorted(p.stem for p in PICTURE_DIR.glob("*.svg"))


def sentences(text, shortest=5):
    """Split narration into sentences, so the voice can start after the first one instead of the whole scene.
    A sentence under `shortest` words joins the next one: very short clips sound choppy.
    Joining the parts with spaces gives back the same words."""
    pieces = [p for p in re.split(r"(?<=[.!?])\s+", " ".join(str(text or "").split())) if p]
    parts = []
    for piece in pieces:
        if parts and len(parts[-1].split()) < shortest:
            parts[-1] = f"{parts[-1]} {piece}"
        else:
            parts.append(piece)
    if len(parts) > 1 and len(parts[-1].split()) < shortest:
        parts[-2:] = [f"{parts[-2]} {parts[-1]}"]
    return parts


def _words(text, limit):
    words = " ".join(str(text or "").split()).split(" ")
    return " ".join(words[:limit]).strip()


def clean_scenes(data, allowed=None):
    """Keep only usable scenes and questions. Raises LessonInvalid if too little is left to teach."""
    allowed = set(allowed if allowed is not None else picture_names())
    scenes = []
    for raw in (data.get("scenes") if isinstance(data, dict) else None) or []:
        if not isinstance(raw, dict):
            continue
        say = _words(raw.get("say"), MAX_WORDS)
        heading = _words(raw.get("heading"), 8)
        if len(say.split()) < 8 or not heading:
            continue
        pictures = [p for p in (raw.get("pictures") or []) if isinstance(p, str) and p in allowed][:3]
        scenes.append({"heading": heading, "say": say, "pictures": pictures or [DEFAULT_PICTURE]})
    if len(scenes) < MIN_SCENES:
        raise LessonInvalid("too few usable scenes")
    scenes = scenes[:MAX_SCENES]

    checks = []
    for raw in (data.get("checks") if isinstance(data, dict) else None) or []:
        if not isinstance(raw, dict):
            continue
        options = [_words(o, 12) for o in (raw.get("options") or []) if str(o or "").strip()][:3]
        answer = raw.get("answer")
        question = _words(raw.get("question"), 25)
        if question and len(options) == 3 and isinstance(answer, int) and 0 <= answer < 3 and len(set(options)) == 3:
            checks.append({"question": question, "options": options, "answer": answer,
                           "why": _words(raw.get("why"), 30)})
    # One question after every second scene.
    for index, check in enumerate(checks[:len(scenes) // 2]):
        scenes[index * 2 + 1]["check"] = check
    return {"scenes": scenes, "version": 1}


SYSTEM = """You turn a school lesson into short illustrated scenes for students aged 10 to 16 in India.
Reply with JSON only."""


def _prompt(chapter, experience, allowed):
    tone = {"lively": "warm, upbeat and curious, like a favourite teacher telling a story",
            "balanced": "warm, friendly and clear",
            "calm": "gentle, calm and very clear, with literal language and no surprises"}[experience]
    return f"""Lesson title: {chapter.get('title', 'Lesson')}
Key ideas: {', '.join(map(str, chapter.get('key_concepts', [])[:8]))}
Lesson text:
{str(chapter.get('narration_script', ''))[:6000]}

Rewrite this lesson as 6 to 8 scenes. Rules:
- Each scene teaches ONE idea in 40 to {MAX_WORDS} words that a narrator will say aloud. Tone: {tone}.
- Start scene 1 with a hook: a question or everyday example a student in India would recognise.
- Short sentences. Explain any new word the first time you use it. Keep every fact from the lesson accurate.
- "heading": 2 to 6 words. "pictures": 1 to 3 names chosen ONLY from this list: {', '.join(allowed)}
- Write 3 or 4 "checks": quick questions about the scenes just before them, each with exactly 3 short options,
  "answer" as the index (0, 1 or 2) of the right option, and "why": one sentence explaining the answer.

JSON shape:
{{"scenes": [{{"heading": "...", "say": "...", "pictures": ["..."]}}],
 "checks": [{{"question": "...", "options": ["...", "...", "..."], "answer": 0, "why": "..."}}]}}"""


def generate_scenes(chapter, experience="lively"):
    allowed = picture_names()
    if experience not in EXPERIENCES:
        experience = "lively"
    return _generate_checked(SYSTEM, _prompt(chapter, experience, allowed),
                             model_setting("CHAPTER_MODEL"),
                             lambda data: clean_scenes(data, allowed), "scenes")
