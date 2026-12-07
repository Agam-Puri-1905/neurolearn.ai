"""Run NeuroLearn for real use (a school server or any computer), instead of Flask's test server.

    python serve.py

Uses Waitress, which works the same on Windows and Linux. HOST and PORT come from .env.
For hosts that run the app for you (such as PythonAnywhere), use wsgi.py instead.
"""
import os

from waitress import serve

from app import app

if __name__ == "__main__":
    host, port = os.getenv("HOST", "0.0.0.0"), int(os.getenv("PORT", "8000"))
    print(f"NeuroLearn is running on http://{'localhost' if host in ('0.0.0.0', '127.0.0.1') else host}:{port}")
    serve(app, host=host, port=port, threads=8)
