"""Regression tests for Phase 0: unsafe start-up settings and log crashes."""
import os
import runpy
import subprocess
import sys
from pathlib import Path

from flask import Flask

import app as app_module

APP_DIR = Path(__file__).resolve().parent.parent


def _run_python(code, **env_overrides):
    env = {**os.environ, **env_overrides}
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=APP_DIR, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def test_secret_key_comes_from_env():
    assert app_module.app.secret_key == "test-secret-key"


def test_refuses_to_start_without_secret_key():
    result = _run_python("import app", SECRET_KEY="")
    assert result.returncode != 0
    assert "SECRET_KEY" in result.stderr


def test_debug_off_and_local_only_by_default(monkeypatch):
    calls = {}
    monkeypatch.setattr(Flask, "run", lambda self, **kwargs: calls.update(kwargs))
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    monkeypatch.delenv("HOST", raising=False)
    runpy.run_path(str(APP_DIR / "app.py"), run_name="__main__")
    assert calls["debug"] is False
    assert calls["host"] == "127.0.0.1"


def test_emoji_logs_do_not_crash_on_windows_console_encoding():
    # A request that prints an emoji, with output redirected like a log file on Windows.
    code = (
        "import app; c = app.app.test_client(); "
        "r = c.get('/api/quiz-data/999'); print('STATUS', r.status_code)"
    )
    result = _run_python(code, PYTHONIOENCODING="cp1252")
    assert "STATUS 404" in result.stdout, result.stderr[-500:]


def test_home_page_loads(client):
    assert client.get("/").status_code == 200
