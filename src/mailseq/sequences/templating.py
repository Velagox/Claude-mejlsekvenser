from __future__ import annotations

import html
from typing import Any, Mapping

from jinja2 import Environment, StrictUndefined, select_autoescape
from jinja2.sandbox import SandboxedEnvironment

_HUBSPOT_ALIASES = {
    "firstName": "firstname",
    "lastName": "lastname",
    "company": "company",
    "email": "email",
    "phone": "phone",
    "website": "website",
    "jobTitle": "jobtitle",
}


def _build_env(autoescape: bool) -> SandboxedEnvironment:
    env = SandboxedEnvironment(
        undefined=StrictUndefined,
        autoescape=autoescape and select_autoescape(enabled_extensions=("html", "htm", "xml")),
        keep_trailing_newline=True,
    )
    env.filters["e"] = html.escape
    return env


_TEXT_ENV: Environment | None = None
_HTML_ENV: Environment | None = None


def _text_env() -> Environment:
    global _TEXT_ENV
    if _TEXT_ENV is None:
        _TEXT_ENV = _build_env(autoescape=False)
    return _TEXT_ENV


def _html_env() -> Environment:
    global _HTML_ENV
    if _HTML_ENV is None:
        _HTML_ENV = _build_env(autoescape=True)
    return _HTML_ENV


def build_context(properties: Mapping[str, Any]) -> dict[str, Any]:
    ctx: dict[str, Any] = {k: (v if v is not None else "") for k, v in properties.items()}
    for alias, source in _HUBSPOT_ALIASES.items():
        if alias not in ctx and source in ctx:
            ctx[alias] = ctx[source]
    return ctx


def render_text(template: str, context: Mapping[str, Any]) -> str:
    return _text_env().from_string(template).render(**context)


def render_html(template: str, context: Mapping[str, Any]) -> str:
    return _html_env().from_string(template).render(**context)
