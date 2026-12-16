"""Headless Streamlit run of the import settings for delimited text (.txt) with a custom separator."""

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402


def _app():
    import io

    import streamlit as st

    from databroom.gui.components import file_upload
    from databroom.gui.utils.session import initialize_session_state

    class Upload(io.BytesIO):
        def __init__(self, data, name):
            super().__init__(data)
            self.name = name
            self.size = len(data)

    initialize_session_state()
    text = st.session_state.get("test_file_text", "id;name\n1;Alice\n2;Bob\n")
    upload = Upload(text.encode("utf-8"), st.session_state.get("test_file_name", "data.txt"))
    if file_upload._is_new_file(upload):
        file_upload._initialize_import_state(upload)
    if st.session_state.get("show_preview"):
        file_upload._render_preview_screen(upload)


def _preview_columns(at):
    return list(at.dataframe[0].value.columns) if len(at.dataframe) else None


@pytest.mark.gui
def test_txt_separator_is_detected_and_loaded():
    at = AppTest.from_function(_app, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert at.selectbox(key="csv_sep_choice").value == ";"
    assert _preview_columns(at) == ["id", "name"]
    load = [b for b in at.button if "Load Data" in b.label][0]
    load.click().run()
    assert not at.exception, at.exception
    broom = at.session_state.broom
    assert list(broom.get_df().columns) == ["id", "name"]
    assert broom.load_report.separator == ";"


@pytest.mark.gui
def test_custom_separator():
    at = AppTest.from_function(_app, default_timeout=60)
    at.session_state["test_file_text"] = "id~name\n1~Alice\n2~Bob\n"
    at.run()
    at.selectbox(key="csv_sep_choice").select("custom").run()
    assert not at.exception, at.exception
    assert len(at.warning) == 1  # nothing typed yet
    assert _preview_columns(at) is None
    at.text_input(key="csv_sep_custom").input("~").run()
    assert not at.exception, at.exception
    assert _preview_columns(at) == ["id", "name"]
    load = [b for b in at.button if "Load Data" in b.label][0]
    load.click().run()
    assert at.session_state.broom.load_report.separator == "~"
