"""Lesson-scene narration.

Uses Kokoro (free, open source, Apache 2.0) when its model files are in voice_model/ (tools/get_voice_model.py).
Without them it falls back to the free Edge voice, so lessons always have sound.
Clips are cached on disk by a hash of the text and voice, so each scene is only spoken once.
"""
import asyncio
import hashlib
import io
import logging
import os
import pathlib
import threading

logger = logging.getLogger(__name__)

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "voice_model"
CACHE_DIR = ROOT / "audio_cache"
DEFAULT_KOKORO_VOICE = "af_heart"
FALLBACK_EDGE_VOICE = "en-IN-NeerjaExpressiveNeural"
MAX_CHARS = 1500

_kokoro = None
_making = threading.Lock()  # one clip at a time: one model, and nobody makes a clip twice


def kokoro_voice():
    return os.getenv("LESSON_VOICE", DEFAULT_KOKORO_VOICE).strip() or DEFAULT_KOKORO_VOICE


def kokoro_ready():
    return (MODEL_DIR / "kokoro.onnx").exists() and (MODEL_DIR / "voices.bin").exists()


def _kokoro_engine():
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        _kokoro = Kokoro(str(MODEL_DIR / "kokoro.onnx"), str(MODEL_DIR / "voices.bin"))
    return _kokoro


def warm_up():
    """Load the voice model ahead of time (about 3 seconds), so the first sentence isn't held up by it."""
    if kokoro_ready() and _kokoro is None:
        with _making:
            _kokoro_engine()


def _speak_kokoro(text, speed):
    import soundfile
    voice = kokoro_voice()
    lang = "en-gb" if voice.startswith("b") else "en-us"
    samples, rate = _kokoro_engine().create(text, voice=voice, speed=speed, lang=lang)
    out = io.BytesIO()
    soundfile.write(out, samples, rate, format="MP3")
    return out.getvalue()


def _speak_edge(text, speed):
    import edge_tts
    percent = round((speed - 1) * 100)

    async def run():
        chunks = []
        async for part in edge_tts.Communicate(text, FALLBACK_EDGE_VOICE, rate=f"{percent:+d}%").stream():
            if part["type"] == "audio":
                chunks.append(part["data"])
        return b"".join(chunks)

    return asyncio.run(run())


def speak(text, speed=1.0):
    """MP3 bytes for the text. Raises ValueError for empty text; other errors mean no voice is available."""
    text = " ".join((text or "").split())[:MAX_CHARS]
    if not text:
        raise ValueError("nothing to say")
    speed = min(max(float(speed), 0.7), 1.3)
    engine = "kokoro" if kokoro_ready() else "edge"
    name = kokoro_voice() if engine == "kokoro" else FALLBACK_EDGE_VOICE
    key = hashlib.sha256(f"{engine}|{name}|{speed:.2f}|{text}".encode("utf-8")).hexdigest()
    cached = CACHE_DIR / f"{key}.mp3"
    if cached.exists():
        return cached.read_bytes()
    with _making:
        if cached.exists():  # made while we waited
            return cached.read_bytes()
        audio = _make(engine, text, speed)
        CACHE_DIR.mkdir(exist_ok=True)
        half_written = cached.with_suffix(".part")
        half_written.write_bytes(audio)
        half_written.replace(cached)
        return audio


def _make(engine, text, speed):
    try:
        return _speak_kokoro(text, speed) if engine == "kokoro" else _speak_edge(text, speed)
    except Exception as error:
        if engine != "kokoro":
            raise
        logger.warning("kokoro voice failed, using edge: %s", type(error).__name__)
        return _speak_edge(text, speed)
