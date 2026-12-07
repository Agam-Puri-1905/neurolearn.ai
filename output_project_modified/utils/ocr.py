"""Read printed text from photos and scanned PDF pages (OCR).

Uses a vision model on Groq, the AI service the app already uses, so there is no new account
or bill on the free plan. Pictures are shrunk, sent once, and never stored. The text that comes
back is always shown to the student or teacher to check before lessons are made from it.
"""
import base64
import io
import os

import requests
from PIL import Image, UnidentifiedImageError

IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".webp")
MAX_PAGES = 10           # free-plan limits allow about this many pages per upload
MAX_SIDE = 1600          # pixels: enough for small textbook print, small enough to send quickly
NO_TEXT = "NO_TEXT"
PROMPT = (
    "Copy all the printed or handwritten text in this picture of study material, exactly as written, "
    "in reading order. Keep headings and line breaks. Do not add, explain, translate or summarise anything. "
    f"If there is no readable text, reply with only {NO_TEXT}."
)


class OcrError(Exception):
    """OCR could not run. The message is safe to show to a student."""


def _as_jpeg(image_bytes):
    """Shrink any picture to a JPEG no wider or taller than MAX_SIDE."""
    try:
        image = Image.open(io.BytesIO(image_bytes))
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise OcrError("We couldn't open that picture. Please try a JPG or PNG photo.")
    image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=85)
    return out.getvalue()


def read_image_text(image_bytes):
    """Return the text in one picture ('' when it has none). Raises OcrError when the service fails."""
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise OcrError("Reading pictures isn't set up yet. Please paste the text instead.")
    picture = base64.b64encode(_as_jpeg(image_bytes)).decode("ascii")
    url = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/") + "/chat/completions"
    payload = {
        "model": os.getenv("OCR_MODEL", "qwen/qwen3.8-27b"),
        "temperature": 0,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{picture}"}},
        ]}],
    }
    try:
        response = requests.post(url, json=payload, timeout=90,
                                 headers={"Authorization": f"Bearer {key}"})
    except requests.RequestException:
        raise OcrError("We couldn't reach the picture reader. Check the internet connection and try again.")
    if response.status_code == 429:
        raise OcrError("The picture reader is busy. Please wait a minute and try again.")
    if not response.ok:
        raise OcrError("The picture reader isn't working right now. Please paste the text instead.")
    try:
        text = (response.json()["choices"][0]["message"]["content"] or "").strip()
    except (ValueError, KeyError, IndexError, TypeError):
        raise OcrError("The picture reader isn't working right now. Please paste the text instead.")
    return "" if text.strip(" .") == NO_TEXT else text


def scanned_pdf_pictures(pdf_file):
    """The biggest picture on each page of a scanned PDF, at most MAX_PAGES pages."""
    from PyPDF2 import PdfReader
    try:
        pages = PdfReader(pdf_file).pages
    except Exception:
        raise OcrError("We couldn't open that PDF. Please try another file, or paste the text instead.")
    if len(pages) > MAX_PAGES:
        raise OcrError(f"This scanned PDF has {len(pages)} pages. Please upload {MAX_PAGES} pages or fewer at a time.")
    pictures = []
    for page in pages:
        try:
            images = [image.data for image in page.images]
        except Exception:
            continue  # a page whose picture is in a format we can't decode is skipped
        if images:
            pictures.append(max(images, key=len))
    return pictures


def read_pictures(pictures):
    """Read several pages and join them, with a blank line between pages."""
    return "\n\n".join(text for text in (read_image_text(p) for p in pictures) if text).strip()
