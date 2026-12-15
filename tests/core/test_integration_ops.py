"""Integration operations (concat, join) across engines and generated code."""

import numpy as np
import pandas as pd
import polars as pl
import pytest

from databroom import Broom
from databroom.generators.base import UntranslatableStepError
from tests.codegen_support import bools_as_numbers, generator, normalize, run_engine, run_python, run_tsql


@pytest.fixture
def loans():
    return pd.DataFrame({
        "loan": [1, 2, 3, 4, 5, 6],
        "cid": ["a", "b", None, "a", "z", "B"],
        "amt": [10.0, 20.0, 30.0, 40.0, np.nan, 60.0],
    })


@pytest.fixture
def datasets():
    return {
        "clients": pd.DataFrame({"cid": ["a", "b", "c", None, "b "], "seg": ["X", "Y", "Z", "N", "W"],
                                 "amt": [1.0, 2.0, 3.0, 4.0, 5.0]}),
        "unique_clients": pd.DataFrame({"code": ["a", "b", "z"], "region": ["N", "S", "E"]}),
        "more_loans": pd.DataFrame({"loan": [7, 8], "cid": ["c", None], "amt": [70, 80],
                                    "extra": ["x", "y"]}),
        "same_loans": pd.DataFrame({"loan": [9], "cid": ["q"], "amt": [90.0]}),
        "side": pd.DataFrame({"s1": [1, 2, 3, 4, 5, 6], "s2": list("uvwxyz")}),
    }


CASES = [
    ("inner", [("join", {"other": "clients", "on": ["cid"], "how": "inner"})]),
    ("left_indicator", [("join", {"other": "clients", "on": ["cid"], "how": "left", "indicator": "_merge"})]),
    ("right", [("join", {"other": "clients", "on": ["cid"], "how": "right"})]),
    ("outer", [("join", {"other": "clients", "on": ["cid"], "how": "outer", "indicator": "src"})]),
    ("semi", [("join", {"other": "clients", "on": ["cid"], "how": "semi"})]),
    ("anti", [("join", {"other": "clients", "on": ["cid"], "how": "anti"})]),
    ("cross", [("join", {"other": "unique_clients", "how": "cross"})]),
    ("left_on_right_on", [("join", {"other": "unique_clients", "left_on": ["cid"], "right_on": ["code"],
                                    "how": "left", "validate": "m:1"})]),
    ("outer_left_on", [("join", {"other": "unique_clients", "left_on": ["cid"], "right_on": ["code"],
                                 "how": "outer"})]),
    ("concat_union", [("concat", {"others": ["more_loans", "same_loans"], "align": "union",
                                  "source_column": "origin"})]),
    ("concat_strict", [("concat", {"others": ["same_loans"]})]),
    ("concat_horizontal", [("concat", {"others": ["side"], "how": "horizontal"})]),
    ("join_then_filter", [("join", {"other": "unique_clients", "left_on": ["cid"], "right_on": ["code"],
                                    "how": "inner"}),
                          ("filter_rows", {"where": "region != 'E'"})]),
]
IDS = [c[0] for c in CASES]


@pytest.mark.parametrize("name,steps", CASES, ids=IDS)
def test_engines_agree(loans, datasets, name, steps):
    pandas_result = run_engine(loans, steps, "pandas", datasets).get_df()
    polars_result = run_engine(loans, steps, "polars", datasets).get_df()
    assert normalize(polars_result) == normalize(pandas_result)


@pytest.mark.parametrize("language", ["python", "pandas", "polars"])
@pytest.mark.parametrize("name,steps", CASES, ids=IDS)
def test_generated_python_matches_engine(loans, datasets, name, steps, language):
    engine = "polars" if language == "polars" else "pandas"
    broom = run_engine(loans, steps, engine, datasets)
    result, _ = run_python(broom, language, loans, datasets)
    assert normalize(result) == normalize(broom.get_df())


@pytest.mark.parametrize("name,steps", CASES, ids=IDS)
def test_r_translation(loans, datasets, name, steps):
    broom = run_engine(loans, steps, "pandas", datasets)
    script = generator(broom, "R").render_script("loans.csv")
    assert "datasets[[" in script and "TODO" not in script


@pytest.fixture(scope="module")
def mssql():
    from tests.sql_support import mssql_connection
    conn = mssql_connection()
    yield conn
    conn.close()


@pytest.mark.integration
@pytest.mark.parametrize("name,steps", CASES, ids=IDS)
def test_generated_tsql_matches_engine(mssql, loans, datasets, name, steps):
    broom = run_engine(loans, steps, "pandas", datasets)
    tables, script = run_tsql(mssql, broom, loans, datasets)
    assert bools_as_numbers(normalize(tables[0])) == bools_as_numbers(normalize(broom.get_df())), script


# ---------------------------------------------------------------------------
# Robustness
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("make", [lambda d: d.copy(), pl.from_pandas], ids=["pandas", "polars"])
def test_join_guards(loans, datasets, make):
    b = Broom(make(loans))
    for alias, other in datasets.items():
        b.add_dataset(alias, make(other))
    with pytest.raises(ValueError, match="1:1' failed"):
        b.join("clients", on=["cid"], validate="1:1")
    b.add_dataset("loans_again", make(loans))  # 'a' appears twice
    with pytest.raises(ValueError, match="m:1' failed"):
        b.join("loans_again", on=["cid"], validate="m:1")
    b.join("clients", on=["cid"], validate="m:1")  # 'b' and 'b ' are different keys
    b.step_back()
    with pytest.raises(ValueError, match="above max_rows"):
        b.join("clients", how="cross", max_rows=10)
    with pytest.raises(ValueError, match="different types"):
        b.join("side", left_on=["loan"], right_on=["s2"])
    with pytest.raises(ValueError, match="not registered"):
        b.join("nope", on=["cid"])
    with pytest.raises(ValueError, match="needs 'on'"):
        b.join("clients")
    with pytest.raises(ValueError, match="different columns"):
        b.concat(["more_loans"])
    with pytest.raises(ValueError, match="same number of rows"):
        b.concat(["clients"], how="horizontal")
    with pytest.raises(ValueError, match="duplicated column names"):
        b.join("clients", on=["cid"], suffix="")
    assert b.get_history() == []


def test_join_with_dataframe_registers_alias(loans, datasets):
    b = Broom(loans.copy()).join(datasets["unique_clients"], left_on=["cid"], right_on=["code"])
    assert b.get_history()[0]["kwargs"]["other"] == "dataset_1"
    assert "dataset_1" in b.datasets


def test_pipeline_with_datasets_roundtrip(loans, datasets, tmp_path):
    clients_csv = tmp_path / "clients.csv"
    datasets["unique_clients"].to_csv(clients_csv, index=False)
    b = Broom(loans.copy()).add_dataset("clients", str(clients_csv))
    b.join("clients", left_on=["cid"], right_on=["code"], how="inner")
    path = tmp_path / "pipeline.json"
    b.save_pipeline(str(path))
    replay = Broom(pl.from_pandas(loans))
    replay.run_pipeline(path=str(path))  # reloads clients.csv from the path in the pipeline
    assert normalize(replay.get_df()) == normalize(b.get_df())


def test_mixed_engines(loans, datasets):
    b = Broom(pl.from_pandas(loans)).add_dataset("clients", datasets["unique_clients"])  # pandas dataset
    b.join("clients", left_on=["cid"], right_on=["code"])
    assert isinstance(b.get_df(), pl.DataFrame)
