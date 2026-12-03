import os
import tempfile

import pytest

# Must be set before app.py is imported: it reads them at import time.
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")

import accounts  # noqa: E402
import app as app_module  # noqa: E402
from db import migrate  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A test client with its own empty database."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    migrate()
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


@pytest.fixture
def outbox(monkeypatch):
    """Captures emails instead of sending them."""
    sent = []
    monkeypatch.setattr(accounts, "send_email", lambda to, subject, body: sent.append(
        {"to": to, "subject": subject, "body": body}))
    return sent
