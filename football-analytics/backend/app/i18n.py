"""Shared bilingual UI dictionary loader for server-rendered templates.

The single source of truth is ``frontend/static/i18n/messages.json``; the
same file is shipped to the browser for client-side rendering and runtime
language switching.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DEFAULT_LANG = "zh-CN"
SUPPORTED_LANGS = ("zh-CN", "en")

_MESSAGES_PATH = (
    Path(__file__).resolve().parents[2] / "frontend" / "static" / "i18n" / "messages.json"
)
_LANG_PATTERN = re.compile(r"^[a-z]{2}(?:-[A-Za-z]{2})?$")


@lru_cache(maxsize=1)
def load_messages() -> dict[str, dict[str, str]]:
    """Load the full bilingual dictionary keyed by message id."""
    with _MESSAGES_PATH.open(encoding="utf-8") as handle:
        messages = json.load(handle)
    for filename in ("content.json", "research.json", "research-replay.json", "research-dynamic.json"):
        content = _MESSAGES_PATH.with_name(filename)
        if content.exists():
            for source, target in json.loads(content.read_text(encoding="utf-8")).items():
                messages["literal." + source] = {"zh-CN": source, "en": target}
    return messages


def normalize_lang(value: str | None) -> str:
    """Map a lang query/localStorage value onto a supported language."""
    if not value or not _LANG_PATTERN.match(value):
        return DEFAULT_LANG
    if value.lower().startswith("en"):
        return "en"
    if value.lower().startswith("zh"):
        return "zh-CN"
    return DEFAULT_LANG


def translate(lang: str, key: str, **params: object) -> str:
    """Render one dictionary entry, interpolating ``{name}`` placeholders."""
    entry = load_messages().get(key)
    if entry is None:
        text = key
    else:
        text = entry.get(lang) or entry.get(DEFAULT_LANG) or key
    if params:
        for name, value in params.items():
            text = text.replace("{" + name + "}", str(value))
    return text


def bootstrap_payload() -> str:
    """Serialize the full dictionary for the client-side i18n bootstrap."""
    payload = json.dumps(load_messages(), ensure_ascii=False)
    # Avoid breaking out of the inline <script> element.
    return payload.replace("</", "<\\/")


def request_lang(request) -> str:
    """Resolve the display language for a page request (URL wins)."""
    return normalize_lang(request.query_params.get("lang"))
