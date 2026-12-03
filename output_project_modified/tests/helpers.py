"""Shared helpers for tests."""
import re
from datetime import date

from db import get_db


def dob_for_age(age):
    """A date of birth (1 January) that makes someone exactly `age` today."""
    return date(date.today().year - age, 1, 1).isoformat()


def signup(client, role="student", age=20, username="riya", email="riya@example.com", **extra):
    data = {
        "role": role, "display_name": username.title(), "username": username, "email": email,
        "date_of_birth": dob_for_age(age), "password": "longpassword", "confirm_password": "longpassword",
        **extra,
    }
    return client.post("/signup", data=data)


def consent_path(email):
    """The path of the approval link inside a captured email."""
    return re.search(r"https?://[^/]+(/\S+)", email["body"]).group(1)


def learner_row(**where):
    (column, value), = where.items()
    return get_db().execute(f"SELECT * FROM learners WHERE {column} = ?", (value,)).fetchone()
