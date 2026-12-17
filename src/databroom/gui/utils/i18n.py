"""
GUI language: the selector in the sidebar and ``t()`` bound to the chosen language.

The choice lives in ``st.session_state["lang"]`` and is mirrored in the URL
(``?lang=es``) so a page refresh or a shared link keeps it.
"""

import streamlit as st

from databroom import i18n

LANG_KEY = "lang"


def lang() -> str:
    """The language of the current session (English until the user picks another)."""
    return i18n.normalize(st.session_state.get(LANG_KEY))


def t(text: str, **kwargs) -> str:
    """Translate an English GUI text into the session language."""
    return i18n.t(text, lang(), **kwargs)


def init_language():
    """Take the initial language from the URL (``?lang=es``) the first time the session runs."""
    if LANG_KEY not in st.session_state:
        st.session_state[LANG_KEY] = i18n.normalize(st.query_params.get(LANG_KEY))


def _sync_query_param():
    code = lang()
    if code == i18n.DEFAULT:
        st.query_params.pop(LANG_KEY, None)
    else:
        st.query_params[LANG_KEY] = code


def render_language_selector():
    """English / Español switch (labels in their own language, so anyone can find theirs)."""
    init_language()
    st.radio("🌐 Language / Idioma", list(i18n.LANGUAGES), format_func=i18n.LANGUAGES.get, horizontal=True,
             key=LANG_KEY, on_change=_sync_query_param)
