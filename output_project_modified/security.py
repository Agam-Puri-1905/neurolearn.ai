"""Protection against forged form posts (CSRF) and password guessing (login rate limits)."""
import hmac
import secrets
import time
from collections import defaultdict, deque

from flask import current_app, jsonify, render_template, request, session
from markupsafe import Markup

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
FORGED_POST = "This page was open too long or came from another site. Please go back, refresh the page and try again."


def csrf_token():
    """The secret for this browser session. Every form and every fetch() must send it back."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def csrf_field():
    return Markup(f'<input type="hidden" name="csrf_token" value="{csrf_token()}">')


def _check_csrf():
    if request.method not in UNSAFE_METHODS or not current_app.config.get("CSRF_ENABLED", True):
        return None
    sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token") or ""
    expected = session.get("csrf_token") or ""
    if expected and hmac.compare_digest(sent.encode("utf-8"), expected.encode("utf-8")):
        return None
    if request.is_json or request.headers.get("X-CSRF-Token") is not None or request.path.startswith("/api/"):
        return jsonify({"error": FORGED_POST}), 400
    return render_template("error.html", message=FORGED_POST), 400


class RateLimiter:
    """Counts failures in memory. Enough for one server process; a restart forgets them."""

    def __init__(self, limit, window_seconds):
        self.limit, self.window = limit, window_seconds
        self.hits = defaultdict(deque)

    def _recent(self, key):
        hits, cutoff = self.hits[key], time.time() - self.window
        while hits and hits[0] < cutoff:
            hits.popleft()
        return hits

    def blocked(self, *keys):
        """Seconds to wait if any key is over the limit, else 0."""
        waits = [self.window - (time.time() - self._recent(k)[0]) for k in keys if len(self._recent(k)) >= self.limit]
        return int(max(waits)) + 1 if waits else 0

    def hit(self, *keys):
        for key in keys:
            self._recent(key).append(time.time())

    def clear(self, *keys):
        for key in keys:
            self.hits.pop(key, None)


# Five wrong passwords for one account means a 15-minute wait. The per-address limits are high
# because a whole school computer lab usually shares one internet address.
login_failures_per_account = RateLimiter(5, 15 * 60)
login_failures_per_ip = RateLimiter(60, 15 * 60)
signups_per_ip = RateLimiter(60, 60 * 60)


def init_security(app):
    app.before_request(_check_csrf)
    app.jinja_env.globals.update(csrf_token=csrf_token, csrf_field=csrf_field)


def wait_message(seconds):
    minutes = max(1, round(seconds / 60))
    return f"Too many tries. For safety, please wait {minutes} minute{'s' if minutes != 1 else ''} and try again."
