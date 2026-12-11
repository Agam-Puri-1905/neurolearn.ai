"""The Sunny Pop palette: every text colour passes WCAG AA (4.5:1) on the backgrounds it is used on,
in light, dark and calm, and pages carry the student's experience so calm students get the softer colours."""
import pathlib
import re

import pytest

from helpers import signup

CSS = (pathlib.Path(__file__).resolve().parent.parent / "static" / "css" / "styles.css").read_text(encoding="utf-8")


def block(selector):
    body = CSS.split(selector + " {", 1)[1].split("}", 1)[0]
    return dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})\s*;", body))


LIGHT = block(":root")
DARK = {**LIGHT, **block('[data-theme="dark"]')}
CALM = {**LIGHT, **block('html[data-experience="calm"]:not([data-theme="dark"])')}


def ratio(a, b):
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


TEXT_ON_PAGE = [(t, bg) for t in ("ink", "ink-2", "ink-3") for bg in ("paper", "surface", "surface-2")] + \
               [(t, bg) for t in ("primary", "accent", "reward", "success", "error") for bg in ("paper", "surface")]
TEXT_ON_FILLS = [("on-bright", "brand-coral"), ("on-bright", "brand-coral-strong"), ("on-bright", "brand-teal"),
                 ("on-bright", "brand-sun"), ("on-primary", "primary")]


@pytest.mark.parametrize("theme_name, theme", [("light", LIGHT), ("dark", DARK), ("calm", CALM)])
@pytest.mark.parametrize("text, background", TEXT_ON_PAGE + TEXT_ON_FILLS)
def test_text_is_readable(theme_name, theme, text, background):
    assert ratio(theme[text], theme[background]) >= 4.5, f"{theme_name}: {text} on {background}"


def test_three_brand_colours():
    assert (LIGHT["brand-coral"], LIGHT["brand-teal"], LIGHT["brand-sun"]) == ("#FF6B4A", "#14B8A6", "#FFC93C")


def test_pages_carry_the_students_experience(client, outbox):
    assert 'data-experience="lively"' in client.get("/").get_data(as_text=True)          # signed out
    signup(client, username="kit", email="kit@example.com")
    with client.session_transaction() as s:
        s["learning_profile"] = {"experience": "calm"}
    assert 'data-experience="calm"' in client.get("/dashboard").get_data(as_text=True)
