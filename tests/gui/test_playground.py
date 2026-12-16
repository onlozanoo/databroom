"""Headless run of the "Learn" tab: every scenario renders, edits update the result, and it links to the sidebar."""

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

from databroom.core import guides, registry  # noqa: E402


def _playground_only():
    from databroom.gui.components.playground import render_playground

    render_playground()


def _with_data():
    import pandas as pd
    import streamlit as st

    from databroom import Broom
    from databroom.gui.components.op_forms import render_catalog_operations
    from databroom.gui.components.playground import render_playground
    from databroom.gui.utils.session import initialize_session_state

    initialize_session_state()
    if st.session_state.broom is None:
        st.session_state.broom = Broom(pd.DataFrame({"balance": [500.0, 1500.0, 2500.0], "segment": ["a", "b", "a"]}))
    with st.sidebar:
        render_catalog_operations()
    render_playground()


def _select(at, name):
    category = registry.get(name).category
    at.selectbox(key="guide_category").select(category).run()
    at.selectbox(key=f"guide_op_{category}").select(name).run()


def _metric(at, label):
    return next(m.value for m in at.metric if m.label == label)


@pytest.mark.gui
def test_every_scenario_renders():
    at = AppTest.from_function(_playground_only, default_timeout=120)
    at.run()
    assert not at.exception
    for guide in guides.GUIDES_LIST:
        _select(at, guide.name)
        for index, scenario in enumerate(guide.scenarios):
            at.radio(key=f"guide_scenario_{guide.name}").set_value(index).run()
            assert not at.exception, (guide.name, scenario.label, at.exception)
            errors = [e.value for e in at.error]
            assert bool(errors) == scenario.fails, (guide.name, scenario.label, errors)
            if not scenario.fails:
                assert len(at.dataframe) >= 2   # input and result
                assert any(code.language == "python" for code in at.code)


@pytest.mark.gui
def test_editing_a_parameter_updates_the_result():
    at = AppTest.from_function(_playground_only, default_timeout=60)
    at.run()
    _select(at, "filter_rows")
    assert _metric(at, "Rows") == "3"            # balance > 1000 keeps 3 of the 8 loans
    at.text_area(key="guide_filter_rows_0_example_0_where").input("balance > 2000").run()
    assert _metric(at, "Rows") == "2"
    assert any("balance > 2000" in c.value for c in at.code)
    at.text_area(key="guide_filter_rows_0_example_0_where").input("unknown > 1").run()
    assert any("unknown" in e.value for e in at.error)
    # back to the scenario values
    at.button(key="guide_reset_filter_rows").click().run()
    assert _metric(at, "Rows") == "3"
    # switching the engine gives the same result
    at.radio(key="guide_engine").set_value("polars").run()
    assert not at.exception and _metric(at, "Rows") == "3"


@pytest.mark.gui
def test_preset_shows_its_expansion_and_output_datasets():
    at = AppTest.from_function(_playground_only, default_timeout=60)
    at.run()
    _select(at, "ratio")
    assert any(c.value.startswith("derive(") for c in at.code)
    _select(at, "validate")
    at.radio(key="guide_scenario_validate").set_value(2).run()
    assert any("quality_report" in s.value for s in at.success)


@pytest.mark.gui
def test_try_on_my_data_and_send_to_the_sidebar():
    at = AppTest.from_function(_with_data, default_timeout=60)
    at.run()
    assert not at.exception
    _select(at, "filter_rows")
    at.radio(key="guide_source").set_value("mine").run()
    assert not at.exception
    assert _metric(at, "Rows") == "2"            # the user's preview: 1500 and 2500
    at.button(key="guide_send_filter_rows").click().run()
    assert not at.exception
    assert at.session_state["catalog_category"] == "selection"
    assert at.session_state["catalog_op_selection"] == "filter_rows"
    assert at.session_state["catalog_filter_rows_where"] == "balance > 1000"
    at.button(key="catalog_apply_filter_rows").click().run()
    assert at.session_state.broom.get_history()[-1]["function"] == "filter_rows"
    assert len(at.session_state.broom.get_df()) == 2


@pytest.mark.gui
def test_sidebar_opens_the_example():
    at = AppTest.from_function(_with_data, default_timeout=60)
    at.run()
    at.selectbox(key="catalog_category").select("transformation").run()
    at.selectbox(key="catalog_op_transformation").select("ratio").run()
    at.button(key="catalog_guide_ratio").click().run()
    assert not at.exception
    assert at.session_state["guide_category"] == "transformation"
    assert at.session_state["guide_op_transformation"] == "ratio"
    assert any("ratio" in i.value for i in at.info)


def _spanish_playground():
    import streamlit as st

    from databroom.gui.components.playground import render_playground

    st.session_state.setdefault("lang", "es")
    render_playground()


@pytest.mark.gui
def test_playground_in_spanish():
    at = AppTest.from_function(_spanish_playground, default_timeout=60)
    at.run()
    _select(at, "filter_rows")
    assert not at.exception
    assert any(h.value == "### Filtrar observaciones" for h in at.markdown)
    assert _metric(at, "Filas") == "3"
    assert any("Filas eliminadas" in m.value for m in at.markdown)
