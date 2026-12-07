"""Which AI service and model each request goes to, and what happens when a model fails."""
import pytest
import requests

from utils import ai_processor as ai


class Reply:
    def __init__(self, status=200, content="ok"):
        self.status_code = status
        self._content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


@pytest.fixture
def calls(monkeypatch):
    sent, replies = [], []

    def fake_post(url, headers, json, timeout):
        sent.append({"url": url, "model": json["model"], "json_mode": "response_format" in json})
        return replies.pop(0) if replies else Reply()
    monkeypatch.setattr(ai.requests, "post", fake_post)
    monkeypatch.setattr("time.sleep", lambda s: None)
    for name in ("SYLLABUS_MODEL", "CHAPTER_MODEL", "FALLBACK_MODEL", "TUTOR_MODEL"):
        monkeypatch.delenv(name, raising=False)
    return sent, replies


def test_defaults_are_current_groq_models(calls):
    sent, _ = calls
    ai.call_llm("system", "user")
    assert sent[0]["model"] == "openai/gpt-oss-120b" and "api.groq.com" in sent[0]["url"]
    assert "llama-3" not in ai.MAIN_MODEL + ai.LIGHT_MODEL


def test_groq_model_names_with_a_slash_still_go_to_groq(calls):
    sent, _ = calls
    ai.call_llm("s", "u", model="qwen/qwen3.8-27b")
    assert "api.groq.com" in sent[0]["url"] and sent[0]["model"] == "qwen/qwen3.8-27b"


@pytest.mark.parametrize("name, sent_model", [("openrouter:meta-llama/x:free", "meta-llama/x:free"),
                                               ("openrouter/free", "openrouter/free")])
def test_openrouter_only_when_asked(calls, name, sent_model):
    sent, _ = calls
    ai.call_llm("s", "u", model=name)
    assert "openrouter.ai" in sent[0]["url"] and sent[0]["model"] == sent_model


def test_retired_model_falls_back_to_the_light_model_at_once(calls):
    sent, replies = calls
    replies.extend([Reply(404), Reply(content="from backup")])
    assert ai.call_llm("s", "u", model="llama-3.3-70b-versatile") == "from backup"
    assert [c["model"] for c in sent] == ["llama-3.3-70b-versatile", "openai/gpt-oss-20b"]


def test_busy_service_is_retried_before_falling_back(calls):
    sent, replies = calls
    replies.extend([Reply(429), Reply(503), Reply(content="third time")])
    assert ai.call_llm("s", "u") == "third time" and len(sent) == 3


def test_when_everything_fails_the_error_is_raised(calls):
    _, replies = calls
    replies.extend([Reply(404)] * 3)
    with pytest.raises(requests.HTTPError):
        ai.call_llm("s", "u")


def test_json_mode_when_the_prompt_asks_for_json(calls):
    sent, _ = calls
    ai.call_llm("Reply in JSON", "u")
    ai.call_llm("Reply in words", "u")
    assert [c["json_mode"] for c in sent] == [True, False]


def test_env_setting_overrides_the_default(calls, monkeypatch):
    monkeypatch.setenv("CHAPTER_MODEL", "openai/gpt-oss-20b")
    assert ai.model_setting("CHAPTER_MODEL") == "openai/gpt-oss-20b"
    monkeypatch.setenv("CHAPTER_MODEL", "")
    assert ai.model_setting("CHAPTER_MODEL") == ai.MAIN_MODEL
