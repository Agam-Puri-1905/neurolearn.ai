import os
import tempfile

import pytest

# Must be set before app.py is imported: it reads them at import time.
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")

import app as app_module  # noqa: E402


@pytest.fixture
def client():
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()
