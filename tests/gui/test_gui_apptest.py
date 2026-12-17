"""Headless Streamlit run of the catalog form, datasets panel and tabs."""

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402


def _app():
    import pandas as pd
    import streamlit as st

    from databroom import Broom
    from databroom.gui.components.datasets import render_datasets_panel
    from databroom.gui.components.op_forms import render_catalog_operations
    from databroom.gui.components.tabs import render_data_tabs
    from databroom.gui.utils.session import initialize_session_state

    initialize_session_state()
    if st.session_state.broom is None:
        st.session_state.broom = Broom(pd.DataFrame({"a": [1.0, 2.0, None], "b": ["x", "y", "x"]}))
        st.session_state.uploaded_file_name = "data.csv"
    render_datasets_panel()
    render_catalog_operations()
    render_data_tabs()


@pytest.mark.gui
def test_catalog_form_applies_operation_and_exports():
    at = AppTest.from_function(_app, default_timeout=60)
    at.run()
    assert not at.exception
    at.selectbox(key="catalog_category").select("transformation").run()
    at.selectbox(key="catalog_op_transformation").select("derive").run()
    at.text_area(key="catalog_derive_expressions").input('{"c": "a * 10"}').run()
    at.button(key="catalog_apply_derive").click().run()
    assert not at.exception, at.exception
    broom = at.session_state.broom
    assert broom.get_history()[-1]["function"] == "derive"
    assert broom.get_df()["c"].tolist()[:2] == [10.0, 20.0]
    # export tab with SQL Server
    labels = [sb.label for sb in at.selectbox]
    lang_box = at.selectbox[labels.index("Select programming language:")]
    lang_box.select("SQL Server (T-SQL)").run()
    assert not at.exception
    assert any("INTO #s1" in code.value for code in at.code)


@pytest.mark.gui
def test_catalog_form_shows_validation_errors():
    at = AppTest.from_function(_app, default_timeout=60)
    at.run()
    at.selectbox(key="catalog_category").select("selection").run()
    at.selectbox(key="catalog_op_selection").select("filter_rows").run()
    at.text_area(key="catalog_filter_rows_where").input("missing > 1").run()
    at.button(key="catalog_apply_filter_rows").click().run()
    assert any("Columns not found" in e.value for e in at.error)
    assert at.session_state.broom.get_history() == []


@pytest.mark.gui
def test_current_data_headers_show_dtypes():
    at = AppTest.from_function(_app, default_timeout=60)
    at.run()
    assert not at.exception
    headers = [list(df.value.columns) for df in at.dataframe]
    assert ["a (float64)", "b (object)"] in headers
    # the real data keeps its column names
    assert list(at.session_state.broom.get_df().columns) == ["a", "b"]


def _main_app():
    from databroom.gui.app import main

    main()


@pytest.mark.gui
def test_language_toggle_switches_the_interface():
    at = AppTest.from_function(_main_app, default_timeout=60)
    at.run()
    assert not at.exception
    assert [tab.label for tab in at.tabs][:2] == ["👋 Home", "🎓 Learn"]
    at.radio(key="lang").set_value("es").run()
    assert not at.exception
    assert [tab.label for tab in at.tabs][:2] == ["👋 Inicio", "🎓 Aprende"]
    # Streamlit < 1.68 returns ['es'], 1.68+ returns 'es': both mean ?lang=es
    lang = at.query_params["lang"]
    assert (lang if isinstance(lang, list) else [lang]) == ["es"]
    assert any(h.value == "📁 Carga de datos" for h in at.header)
    at.radio(key="lang").set_value("en").run()
    assert "lang" not in at.query_params


@pytest.mark.gui
def test_language_from_the_url():
    at = AppTest.from_function(_main_app, default_timeout=60)
    at.query_params["lang"] = "es"
    at.run()
    assert not at.exception
    assert at.radio(key="lang").value == "es"
    assert [tab.label for tab in at.tabs][:2] == ["👋 Inicio", "🎓 Aprende"]
