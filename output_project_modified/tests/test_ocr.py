"""Reading text from photos and scanned PDFs (OCR). The AI service is faked: no network, no cost."""
import base64
import io

import pytest
import requests
from PIL import Image

from helpers import signup
from utils import ocr


class FakeReply:
    def __init__(self, status=200, text="Plants make food from sunlight."):
        self.status_code, self.ok, self._text = status, status < 400, text

    def json(self):
        return {"choices": [{"message": {"content": self._text}}]}


@pytest.fixture
def reader(monkeypatch):
    """Fake picture reader that records what was sent."""
    sent = []
    reply = {"value": FakeReply()}

    def fake_post(url, json, timeout, headers):
        sent.append({"url": url, "json": json, "headers": headers})
        if isinstance(reply["value"], Exception):
            raise reply["value"]
        return reply["value"]
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(ocr.requests, "post", fake_post)
    return sent, reply


@pytest.fixture
def anna(client, outbox):
    signup(client, username="anna", email="anna@example.com")
    return client


def picture(size=(400, 300), fmt="PNG"):
    out = io.BytesIO()
    Image.new("RGB", size, "white").save(out, format=fmt)
    return out.getvalue()


def scanned_pdf(pages=2):
    out = io.BytesIO()
    images = [Image.new("RGB", (300, 400), "white") for _ in range(pages)]
    images[0].save(out, format="PDF", save_all=True, append_images=images[1:])
    return out.getvalue()


def upload(client, data, name):
    return client.post("/upload", data={"content_type": "file", "file": (io.BytesIO(data), name)},
                       content_type="multipart/form-data")


def test_a_photo_comes_back_as_text_to_check_before_any_lesson(anna, reader):
    reply = upload(anna, picture(), "page.jpg")
    assert reply.status_code == 200
    assert reply.get_json() == {"ocrText": "Plants make food from sunlight.", "pages": 1}
    with anna.session_transaction() as s:
        assert "raw_content" not in s          # nothing is made until the student checks the text


def test_the_photo_is_sent_once_as_a_small_jpeg_and_never_logged(anna, reader, capsys):
    sent, _ = reader
    upload(anna, picture(size=(5000, 3000)), "page.png")
    assert len(sent) == 1
    content = sent[0]["json"]["messages"][0]["content"]
    data_url = content[1]["image_url"]["url"]
    assert data_url.startswith("data:image/jpeg;base64,")
    shrunk = Image.open(io.BytesIO(base64.b64decode(data_url.split(",", 1)[1])))
    assert max(shrunk.size) <= ocr.MAX_SIDE
    assert sent[0]["json"]["temperature"] == 0 and sent[0]["url"].endswith("/chat/completions")
    assert "Plants make food" not in capsys.readouterr().out


def test_a_scanned_pdf_is_read_page_by_page(anna, reader):
    sent, _ = reader
    reply = upload(anna, scanned_pdf(pages=3), "chapter.pdf").get_json()
    assert reply["pages"] == 3 and len(sent) == 3
    assert reply["ocrText"].count("Plants make food") == 3


def test_scanned_pdfs_with_too_many_pages_are_refused_before_any_ai_call(anna, reader):
    sent, _ = reader
    reply = upload(anna, scanned_pdf(pages=ocr.MAX_PAGES + 1), "book.pdf")
    assert reply.status_code == 400 and f"{ocr.MAX_PAGES} pages or fewer" in reply.get_json()["error"]
    assert sent == []


def test_a_picture_with_no_words(anna, reader):
    reader[1]["value"] = FakeReply(text="NO_TEXT")
    reply = upload(anna, picture(), "blank.jpg")
    assert reply.status_code == 400 and "clearer photo" in reply.get_json()["error"]


@pytest.mark.parametrize("failure, message", [
    (FakeReply(status=429), "busy"),
    (FakeReply(status=500), "paste the text"),
    (requests.ConnectionError(), "internet connection"),
])
def test_service_problems_give_a_clear_message(anna, reader, failure, message):
    reader[1]["value"] = failure
    reply = upload(anna, picture(), "page.jpg")
    assert reply.status_code == 400 and message in reply.get_json()["error"]


def test_without_an_ai_key_it_says_so(anna, reader, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    assert "isn't set up" in upload(anna, picture(), "page.jpg").get_json()["error"]


def test_a_broken_picture_is_refused(anna, reader):
    reply = upload(anna, b"not really a picture", "page.jpg")
    assert reply.status_code == 400 and "couldn't open that picture" in reply.get_json()["error"]
    assert reader[0] == []


def test_other_file_types_are_refused(anna, reader):
    reply = upload(anna, b"hello", "notes.docx")
    assert reply.status_code == 400 and "JPG or PNG" in reply.get_json()["error"]


def test_very_big_files_are_refused_with_a_clear_message(anna, reader):
    reply = upload(anna, b"x" * (16 * 1024 * 1024), "huge.jpg")
    assert reply.status_code == 413 and "15 MB" in reply.get_json()["error"]


def test_checked_text_then_makes_lessons_as_usual(anna, reader):
    text = upload(anna, picture(), "page.jpg").get_json()["ocrText"]
    reply = anna.post("/upload", data={"content_type": "text", "text_input": text + " Fixed by Anna."})
    assert reply.get_json()["redirect"] == "/onboarding"


def test_upload_page_accepts_photos_and_explains_the_check(anna):
    page = anna.get("/").get_data(as_text=True)
    assert ".jpg" in page and "photo of a textbook page" in page and "Please check it" in page
