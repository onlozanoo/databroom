"""Pure helpers of the GUI operation forms (no Streamlit server needed)."""

import pandas as pd
import pytest

from databroom import Broom
from databroom.core import registry
from databroom.gui.components.datasets import is_pickle, suggest_alias
from databroom.gui.components.op_forms import OMIT, build_params, catalog_specs, categories, initial_text, parse_raw


def test_every_category_has_catalog_operations():
    cats = categories()
    assert "validation" in cats and "transformation" in cats
    assert all(not s.legacy for s in catalog_specs())
    assert {s.name for s in catalog_specs()} == {s.name for s in registry.all_operations(include_legacy=False)}


def test_initial_text_uses_examples():
    spec = registry.get("derive")
    assert '"margin"' in initial_text(spec, spec.param("expressions"))
    assert initial_text(spec, spec.param("zero_division")) == "null"


def test_parse_raw():
    spec = registry.get("filter_rows")
    assert parse_raw(spec.param("where"), " amount > 0 ") == "amount > 0"
    assert parse_raw(spec.param("where"), '{"column": "a", "op": ">", "value": 1}') == {"column": "a", "op": ">",
                                                                                        "value": 1}
    agg = registry.get("aggregate")
    assert parse_raw(agg.param("aggs"), '[{"func": "size"}]') == [{"func": "size"}]
    with pytest.raises(ValueError, match="valid JSON"):
        parse_raw(agg.param("aggs"), "[{bad")
    assert parse_raw(agg.param("group_by"), []) is OMIT
    assert parse_raw(registry.get("case_when").param("default"), "low") == "low"


def test_build_params_and_apply():
    spec = registry.get("ratio")
    params = build_params(spec, {"numerator": '"a"', "denominator": '"b"', "alias": "r", "scale": 1.0,
                                 "zero_division": "null"})
    assert params == {"numerator": "a", "denominator": "b", "alias": "r"}
    broom = Broom(pd.DataFrame({"a": [1.0, 2.0], "b": [2.0, 0.0]})).apply("ratio", **params)
    assert broom.get_df()["r"].tolist()[0] == 0.5
    with pytest.raises(ValueError, match="required"):
        build_params(spec, {"numerator": "", "denominator": '"b"', "alias": "r"})


def test_dataset_helpers():
    assert suggest_alias("Clientes 2024.csv") == "Clientes_2024"
    assert suggest_alias("2024.csv") == "ds_2024"
    assert is_pickle("x.PKL") and not is_pickle("x.csv")
