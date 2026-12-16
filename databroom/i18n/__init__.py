"""
Interface languages.

English is the source language: every user-facing text in the code is written
in English, and a translation maps that English text to another language
(gettext style), so a missing translation falls back to English instead of
failing. The CLI is English only; the GUI lets the user switch language.

Translations live in one module per language and kind of text:

- ``<lang>_content``: operation metadata shared with the CLI and the docs
  (parameter help, categories, guides, catalog, expression functions).
- ``<lang>_ui``: GUI texts.

Both are plain ``MESSAGES = {english: translation}`` dictionaries. Texts with
``{placeholders}`` are formatted after translation: ``t("Loaded: {name}", lang, name=...)``.
"""

from importlib import import_module
from typing import Any, Dict, Optional

DEFAULT = "en"
LANGUAGES: Dict[str, str] = {"en": "English", "es": "Español"}

_PARTS = ("content", "ui")
_CACHE: Dict[str, Dict[str, str]] = {}


def normalize(lang: Optional[str]) -> str:
    """A supported language code ('es-CO' -> 'es'); anything else falls back to English."""
    code = str(lang or DEFAULT).strip().lower().replace("_", "-").split("-")[0]
    return code if code in LANGUAGES else DEFAULT


def messages(lang: Optional[str]) -> Dict[str, str]:
    """The translation table of a language (empty for English)."""
    lang = normalize(lang)
    if lang == DEFAULT:
        return {}
    if lang not in _CACHE:
        table: Dict[str, str] = {}
        for part in _PARTS:
            table.update(import_module(f"{__name__}.{lang}_{part}").MESSAGES)
        _CACHE[lang] = table
    return _CACHE[lang]


def t(text: str, lang: Optional[str] = DEFAULT, **kwargs: Any) -> str:
    """Translate English ``text`` into ``lang`` and fill its placeholders (only when given)."""
    out = messages(lang).get(text, text) if text else text
    return out.format(**kwargs) if kwargs else out


def has(text: str, lang: str) -> bool:
    """Whether ``text`` has a translation in ``lang`` (English always has it)."""
    return normalize(lang) == DEFAULT or text in messages(lang)


def category_label(key: str, lang: Optional[str] = DEFAULT) -> str:
    """Display label of an operation category."""
    from databroom.core.registry import CATEGORIES

    return t(CATEGORIES.get(key, key), lang)
