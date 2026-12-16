"""
Every pandas operation must have a polars mirror that behaves the same way.
"""

import inspect

import pandas as pd
import polars as pl
import pytest
from pandas.testing import assert_frame_equal

from databroom import Broom
from databroom.core import cleaning_ops
from databroom.core.backends import PRIMITIVE_OPERATIONS, pandas_ops, polars_ops
from databroom.core.pipeline import available_functions


def _public_functions(module):
    return {
        name: obj for name, obj in inspect.getmembers(module, inspect.isfunction)
        if not name.startswith("_") and obj.__module__ == module.__name__
    }


def test_every_pandas_op_has_a_polars_mirror():
    pandas_funcs = _public_functions(pandas_ops)
    polars_funcs = _public_functions(polars_ops)
    assert set(pandas_funcs) == set(polars_funcs) == set(PRIMITIVE_OPERATIONS)


@pytest.mark.parametrize("name", PRIMITIVE_OPERATIONS)
def test_mirror_signatures_match(name):
    pandas_params = list(inspect.signature(getattr(pandas_ops, name)).parameters.items())
    polars_params = list(inspect.signature(getattr(polars_ops, name)).parameters.items())
    assert [(k, p.default) for k, p in pandas_params] == [(k, p.default) for k, p in polars_params]


def test_every_primitive_is_exposed_by_the_dispatcher():
    assert set(PRIMITIVE_OPERATIONS) <= set(available_functions)


def test_pipeline_discovers_only_public_operations():
    assert all(not name.startswith("_") for name in available_functions)
    assert "is_polars" not in available_functions


@pytest.fixture
def dirty():
    return pd.DataFrame({
        "Column Name": [1.0, 2.0, None, 4.0, 5.0],
        "Año Niño": ["2020", "2021", None, "2023", "2024"],
        "Empty Col": [None, None, None, None, None],
        "Accented Names": ["José", "François", "Müller", "Øystein", None],
        "Messy Strings": [" UPPER case ", "MiXeD CaSe", "  whitespace  ", "normal", "x  y"],
    })


@pytest.fixture
def headers_df():
    return pd.DataFrame({
        "c0": ["id", "1", "2", "3"],
        "c1": ["name", "a", "b", "c"],
        "c2": ["city", "x", "y", "z"],
    })


CASES = [
    ("remove_empty_cols", {}),
    ("remove_empty_cols", {"threshold": 0.5}),
    ("remove_empty_rows", {}),
    ("remove_empty_rows", {"threshold": 0.5}),
    ("clean_columns", {}),
    ("clean_columns", {"remove_empty": False, "snake_case": False}),
    ("clean_rows", {}),
    ("clean_rows", {"remove_empty": False, "snakecase": False}),
    ("clean_all", {}),
    ("standardize_column_names", {}),
    ("normalize_column_names", {}),
    ("normalize_values", {}),
    ("standardize_values", {}),
    ("rename_column", {"old": "Column Name", "new": "value"}),
    ("reorder_columns", {"columns": ["Messy Strings", "Año Niño"]}),
    ("drop_columns", {"columns": "Empty Col, Año Niño"}),
    ("keep_columns", {"columns": ["Messy Strings", "Column Name"]}),
    ("remove_n_rows", {"n": 2}),
    ("remove_n_rows", {"n": 2, "last": True}),
    ("remove_n_rows", {"n": 0, "last": True}),
]


def _normalize(df):
    """Compare values only: drop the index and let dtypes differ (polars infers differently)."""
    return df.reset_index(drop=True).astype(object).where(df.reset_index(drop=True).notna(), None)


@pytest.mark.parametrize("name,kwargs", CASES, ids=[f"{n}-{i}" for i, (n, _) in enumerate(CASES)])
def test_pandas_and_polars_results_match(dirty, name, kwargs):
    func = getattr(cleaning_ops, name)
    pandas_result = func(dirty.copy(), **kwargs)
    polars_result = func(pl.from_pandas(dirty), **kwargs)

    assert isinstance(polars_result, pl.DataFrame)
    assert_frame_equal(_normalize(polars_result.to_pandas()), _normalize(pandas_result), check_dtype=False)


@pytest.mark.parametrize("drop", [True, False])
def test_promote_headers_parity(headers_df, drop):
    pandas_result = cleaning_ops.promote_headers(headers_df, row_index=0, drop_promoted_row=drop)
    polars_result = cleaning_ops.promote_headers(pl.from_pandas(headers_df), row_index=0, drop_promoted_row=drop)
    assert_frame_equal(_normalize(polars_result.to_pandas()), _normalize(pandas_result), check_dtype=False)


def test_promote_headers_polars_dedupes_names():
    df = pl.DataFrame({"a": ["x", "1"], "b": ["x", "2"]})
    result = cleaning_ops.promote_headers(df)
    assert result.columns == ["x", "x_1"]


def test_clean_columns_polars_rejects_duplicate_names():
    df = pl.DataFrame({"Name": [1], "name": [2]})
    with pytest.raises(ValueError, match="duplicate column names"):
        cleaning_ops.clean_columns(df)


def test_remove_n_rows_zero_last_keeps_everything(dirty):
    assert len(cleaning_ops.remove_n_rows(dirty, n=0, last=True)) == len(dirty)
    assert cleaning_ops.remove_n_rows(pl.from_pandas(dirty), n=0, last=True).height == len(dirty)


@pytest.mark.parametrize("make", [lambda d: d, pl.from_pandas], ids=["pandas", "polars"])
def test_validation_errors_identical(dirty, make):
    df = make(dirty)
    with pytest.raises(ValueError, match="does not exist"):
        cleaning_ops.rename_column(df, old="missing", new="x")
    with pytest.raises(ValueError, match="Columns not found for dropping"):
        cleaning_ops.drop_columns(df, columns=["missing"])
    with pytest.raises(ValueError, match="row_index must be between"):
        cleaning_ops.promote_headers(df, row_index=99)
    with pytest.raises(ValueError, match="non-negative"):
        cleaning_ops.remove_n_rows(df, n=-1)


def test_rejects_non_dataframes():
    with pytest.raises(ValueError, match="pandas or polars DataFrame"):
        cleaning_ops.remove_empty_cols([1, 2, 3])


def test_broom_history_and_step_back_on_polars(dirty):
    broom = Broom(pl.from_pandas(dirty))
    assert broom.engine == "polars"
    broom.clean_columns().clean_rows()
    history = broom.get_history()
    assert [h["function"] for h in history] == ["clean_columns", "clean_rows"]
    assert history[0]["shape_change"]["before"] == (5, 5)
    broom.step_back()
    assert broom.get_df().shape == history[0]["shape_change"]["after"]
    broom.reset()
    assert broom.get_df().shape == (5, 5) and broom.get_history() == []


def test_saved_pipeline_runs_on_other_engine(dirty, tmp_path):
    path = str(tmp_path / "pipeline.json")
    pandas_broom = Broom(dirty.copy()).clean_all().drop_columns(["accented_names"])
    pandas_broom.save_pipeline(path)

    polars_broom = Broom(pl.from_pandas(dirty))
    polars_broom.pipeline.run_pipeline(path)
    assert_frame_equal(
        _normalize(polars_broom.to_pandas()), _normalize(pandas_broom.get_df()), check_dtype=False
    )
