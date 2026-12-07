"""Entry point for hosts that run the app for you (PythonAnywhere and similar). See docs/DEPLOY.md."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)   # session files, the database and .env are found relative to this folder

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(HERE, ".env"))

from app import app as application  # noqa: E402,F401
