from __future__ import annotations

import pytest
from jinja2 import UndefinedError

from mailseq.sequences.templating import build_context, render_html, render_text


def test_build_context_maps_hubspot_aliases():
    ctx = build_context({"firstname": "Ada", "company": "Analytical Engines"})
    assert ctx["firstName"] == "Ada"
    assert ctx["company"] == "Analytical Engines"


def test_build_context_preserves_existing_keys():
    ctx = build_context({"firstname": "Ada", "firstName": "AdaOverride"})
    assert ctx["firstName"] == "AdaOverride"


def test_build_context_replaces_none_with_empty_string():
    ctx = build_context({"firstname": None})
    assert ctx["firstname"] == ""
    assert ctx["firstName"] == ""


def test_render_text_interpolates_variables():
    ctx = build_context({"firstname": "Ada", "company": "AE"})
    out = render_text("Hej {{ firstName }} på {{ company }}!", ctx)
    assert out == "Hej Ada på AE!"


def test_render_html_autoescapes():
    ctx = build_context({"firstname": "<script>"})
    out = render_html("<p>{{ firstName }}</p>", ctx)
    assert "<script>" not in out
    assert "&lt;script&gt;" in out


def test_render_text_does_not_autoescape():
    ctx = build_context({"note": "a & b"})
    out = render_text("{{ note }}", ctx)
    assert out == "a & b"


def test_missing_variable_raises():
    with pytest.raises(UndefinedError):
        render_text("Hej {{ firstName }}", {})


def test_sandboxed_environment_blocks_attribute_access():
    from jinja2.exceptions import SecurityError

    with pytest.raises(SecurityError):
        render_text("{{ ().__class__ }}", {})
