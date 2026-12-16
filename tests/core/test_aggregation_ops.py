"""Aggregation and time-series operations across engines and generated code."""

import numpy as np
import pandas as pd
import polars as pl
import pytest

from databroom import Broom
from tests.codegen_support import bools_as_numbers, generator, normalize, run_engine, run_python, run_tsql


@pytest.fixture
def panel():
    return pd.DataFrame({
        "acc": ["a", "a", "b", "a", "b", None, "b", "a"],
        "month": [3, 1, 2, 2, 1, 1, 3, 4],
        "bal": [10.0, 20.0, np.nan, 40.0, 50.0, 60.0, 0.0, 25.0],
        "w": [1.0, 2.0, 3.0, 4.0, 0.0, 1.0, 2.0, 1.0],
        "dpd": [0, 95, 10, 0, 120, 0, 30, 91],
        "obs": pd.to_datetime(["2024-01-31"] * 8),
        "event": pd.to_datetime(["2024-03-15", None, "2025-02-01", "2024-01-31", "2024-12-31", "2023-12-01",
                                 "2025-01-31", "2024-02-01"]),
    })


CASES = [
    ("agg_group", [("aggregate", {"group_by": ["acc"], "aggs": [
        {"column": "bal", "func": "sum"}, {"column": "bal", "func": "mean"}, {"func": "size"},
        {"column": "bal", "func": "count"}, {"column": "bal", "func": "min"}, {"column": "bal", "func": "max"},
        {"column": "bal", "func": "std"}, {"column": "bal", "func": "var"}, {"column": "bal", "func": "first"},
        {"column": "bal", "func": "last"}, {"column": "bal", "func": "n_null"}, {"column": "bal", "func": "pct_null"},
        {"func": "pct_rows"}, {"column": "dpd", "func": "nunique"}]})]),
    ("agg_median_weighted", [("aggregate", {"group_by": ["acc"], "aggs": [
        {"column": "bal", "func": "median"}, {"column": "bal", "func": "weighted_mean", "weight": "w", "alias": "wavg"}],
        "sort_by": ["wavg"], "descending": True})]),
    ("agg_no_groups", [("aggregate", {"aggs": [{"column": "bal", "func": "sum"}, {"func": "size"},
                                               {"column": "acc", "func": "nunique"}, {"column": "acc", "func": "min"}]})]),
    ("agg_output", [("aggregate", {"group_by": ["acc"], "aggs": [{"func": "size"}], "output": "sizes"}),
                    ("filter_rows", {"where": "bal > 15"})]),
    ("value_counts", [("value_counts", {"columns": ["acc"], "normalize": True})]),
    ("value_counts_two", [("value_counts", {"columns": ["acc", "dpd"], "sort": False})]),
    ("weighted_rows", [("weighted_average", {"value": "bal", "weight": "w", "group_by": ["acc"], "keep_rows": True})]),
    ("weighted_groups", [("weighted_average", {"value": "bal", "weight": "w", "group_by": ["acc"]})]),
    ("lag_lead", [("lag", {"column": "bal", "group_by": ["acc"], "order_by": ["month"]}),
                  ("lead", {"column": "bal", "periods": 2, "order_by": ["month"]})]),
    ("diff_pct", [("window", {"column": "bal", "func": "diff", "group_by": ["acc"], "order_by": ["month"]}),
                  ("window", {"column": "bal", "func": "pct_change", "order_by": ["month"]})]),
    ("cumulative", [("cumulative_sum", {"column": "bal", "group_by": ["acc"], "order_by": ["month"]}),
                    ("window", {"column": "dpd", "func": "cummax", "group_by": ["acc"], "order_by": ["month"],
                                "direction": "forward", "alias": "worst_future"}),
                    ("window", {"column": "bal", "func": "cummin", "order_by": ["month"], "alias": "low"}),
                    ("window", {"column": "bal", "func": "cumcount", "group_by": ["acc"], "order_by": ["month"],
                                "alias": "n"})]),
    ("rank", [("window", {"column": "bal", "func": "rank", "group_by": ["acc"], "alias": "r_min"}),
              ("window", {"column": "dpd", "func": "rank", "rank_method": "dense", "descending": True, "alias": "r_d"}),
              ("window", {"column": "dpd", "func": "rank", "rank_method": "average", "alias": "r_avg"}),
              ("window", {"column": "dpd", "func": "rank", "rank_method": "max", "alias": "r_max"}),
              ("window", {"column": "dpd", "func": "rank", "rank_method": "first", "order_by": ["month"],
                          "alias": "r_first"})]),
    ("rolling", [("window", {"column": "bal", "func": "rolling_mean", "size": 2, "order_by": ["month"], "alias": "rm"}),
                 ("window", {"column": "bal", "func": "rolling_sum", "size": 3, "min_periods": 2, "group_by": ["acc"],
                             "order_by": ["month"], "direction": "forward", "alias": "rs"}),
                 ("window", {"column": "dpd", "func": "rolling_max", "size": 2, "alias": "rx"})]),
    ("group_stats", [("window", {"column": "bal", "func": "mean", "group_by": ["acc"], "alias": "acc_mean"}),
                     ("window", {"column": "bal", "func": "sum", "alias": "total"}),
                     ("window", {"column": "bal", "func": "size", "group_by": ["acc"], "alias": "acc_n"}),
                     ("window", {"column": "bal", "func": "median", "group_by": ["acc"], "alias": "acc_med"})]),
    ("time_window", [("time_window_flag", {"date": "event", "reference": "obs", "start": 0, "end": 12,
                                           "alias": "in_12m"}),
                     ("time_window_flag", {"date": "event", "reference": "obs", "start": -30, "end": 0,
                                           "unit": "days", "closed": "both", "alias": "last_30d"})]),
    ("cumulative_flag", [("cumulative_flag", {"where": "dpd >= 90", "alias": "bad_future", "group_by": ["acc"],
                                              "order_by": ["month"], "direction": "forward", "size": 2}),
                         ("cumulative_flag", {"where": "dpd >= 90", "alias": "ever_bad", "group_by": ["acc"],
                                              "order_by": ["month"]})]),
]
IDS = [c[0] for c in CASES]


@pytest.mark.parametrize("name,steps", CASES, ids=IDS)
def test_engines_agree(panel, name, steps):
    pandas_broom = run_engine(panel, steps, "pandas")
    polars_broom = run_engine(panel, steps, "polars")
    assert normalize(polars_broom.get_df()) == normalize(pandas_broom.get_df())
    for alias in pandas_broom.pipeline.datasets.derived():
        assert normalize(polars_broom.get_dataset(alias)) == normalize(pandas_broom.get_dataset(alias))


@pytest.mark.parametrize("language", ["python", "pandas", "polars"])
@pytest.mark.parametrize("name,steps", CASES, ids=IDS)
def test_generated_python_matches_engine(panel, name, steps, language):
    engine = "polars" if language == "polars" else "pandas"
    broom = run_engine(panel, steps, engine)
    result, datasets = run_python(broom, language, panel)
    assert normalize(result) == normalize(broom.get_df())
    for alias in broom.pipeline.datasets.derived():
        assert normalize(datasets[alias]) == normalize(broom.get_dataset(alias))


@pytest.mark.parametrize("name,steps", CASES, ids=IDS)
def test_r_translation(panel, name, steps):
    broom = run_engine(panel, steps, "pandas")
    assert "TODO" not in generator(broom, "R").render_script("panel.csv")


@pytest.fixture(scope="module")
def mssql():
    from tests.sql_support import mssql_connection
    conn = mssql_connection()
    yield conn
    conn.close()


@pytest.mark.integration
@pytest.mark.parametrize("name,steps", CASES, ids=IDS)
def test_generated_tsql_matches_engine(mssql, panel, name, steps):
    broom = run_engine(panel, steps, "pandas")
    tables, script = run_tsql(mssql, broom, panel)
    assert bools_as_numbers(normalize(tables[0])) == bools_as_numbers(normalize(broom.get_df())), script
    for table, alias in zip(tables[1:], broom.pipeline.datasets.derived()):
        assert bools_as_numbers(normalize(table)) == bools_as_numbers(normalize(broom.get_dataset(alias))), script


def test_output_keeps_data_and_step_back_removes_dataset(panel):
    b = Broom(panel.copy()).value_counts(["acc"], output="freq")
    assert b.get_df().shape == panel.shape
    assert "freq" in b.datasets
    b.step_back()
    assert "freq" not in b.datasets


@pytest.mark.parametrize("make", [lambda d: d.copy(), pl.from_pandas], ids=["pandas", "polars"])
def test_validation(panel, make):
    b = Broom(make(panel))
    with pytest.raises(ValueError, match="Unknown aggregation"):
        b.aggregate([{"column": "bal", "func": "mode"}])
    with pytest.raises(ValueError, match="requires numeric"):
        b.aggregate([{"column": "acc", "func": "mean"}])
    with pytest.raises(ValueError, match="needs 'size'"):
        b.window("bal", "rolling_sum")
    with pytest.raises(ValueError, match="negative 'periods'"):
        b.window("bal", "shift", direction="forward")
    with pytest.raises(ValueError, match="Duplicated output"):
        b.aggregate([{"column": "bal", "func": "sum", "alias": "x"}, {"column": "w", "func": "sum", "alias": "x"}])
    assert b.get_history() == []


def test_empty_frames(panel):
    for make in (lambda d: d.copy(), pl.from_pandas):
        b = Broom(make(panel.iloc[0:0]))
        b.aggregate([{"column": "bal", "func": "sum"}, {"func": "size"}], output="totals")
        assert normalize(b.get_dataset("totals"))[1] == [[0.0, 0.0]]
        b.window("bal", "cumsum", group_by=["acc"]).value_counts(["acc"])
        assert b.get_df().shape[0] == 0
