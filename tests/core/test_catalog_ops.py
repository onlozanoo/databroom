"""
Catalog operations: pandas / polars parity and equivalence of the generated
Broom, pandas, polars, R (translation) and T-SQL (live, optional) code.
"""

import numpy as np
import pandas as pd
import polars as pl
import pytest

from databroom import Broom
from databroom.generators.base import UntranslatableStepError
from tests.codegen_support import bools_as_numbers, generator, normalize, run_engine, run_python, run_tsql


@pytest.fixture
def data():
    return pd.DataFrame({
        "id": [" 12", "7 ", "12", "x-1", "0003", "7 "],
        "name": ["José  Pérez", "ana", None, "Ana", "  Bob ", "ana"],
        "amount": [100.0, np.nan, 50.0, 0.0, -20.5, np.nan],
        "qty": [1, 2, 3, 4, 5, 2],
        "rate": [0.1, 0.2, np.nan, 0.05, 0.0, 0.2],
        "segment": ["A", "B", "A", None, "C", "B"],
        "flag_txt": ["yes", "no", "1", "0", "maybe", None],
        "num_txt": ["1", "2.5", " 3 ", "x", None, "4"],
        "date_txt": ["2024-01-31", "2024-02-15 10:30:00", None, "bad", "2023-12-01", "2024-02-15"],
        "d": pd.to_datetime(["2024-01-31", "2024-02-15", None, "2023-12-01", "2024-06-30", "2024-02-15"]),
    })


# (id, steps, languages that must NOT translate it)
CASES = [
    ("select_keep", [("select_columns", {"columns": ["qty", "id"]})], set()),
    ("select_dtypes", [("select_columns", {"dtypes": ["numeric"]})], set()),
    ("select_pattern_drop", [("select_columns", {"pattern": "^(d|date)", "mode": "drop"})], set()),
    ("filter_expr", [("filter_rows", {"where": "amount >= 0 or is_null(amount)"})], set()),
    ("filter_dsl", [("filter_rows", {"where": {"any": [{"column": "segment", "op": "in", "value": ["A", "C"]},
                                                       {"column": "qty", "op": ">", "value": 4}]}})], set()),
    ("filter_drop", [("filter_rows", {"where": "contains(name, 'na')", "keep": False})], set()),
    ("filter_dates", [("filter_rows", {"where": "d >= date('2024-01-31') and d < date('2024-06-01')"})], set()),
    ("missing_drop_any", [("handle_missing", {"strategy": "drop_any", "columns": ["amount", "segment"]})], set()),
    ("missing_drop_all", [("handle_missing", {"strategy": "drop_all", "columns": ["amount", "rate"]})], set()),
    ("missing_value", [("handle_missing", {"strategy": "value", "columns": ["amount", "rate"], "value": 0,
                                           "add_indicator": True})], set()),
    ("missing_text_value", [("handle_missing", {"strategy": "value", "columns": ["segment"], "value": "N/A"})], set()),
    ("missing_mean", [("handle_missing", {"strategy": "mean", "columns": ["amount"]})], set()),
    ("missing_median_group", [("handle_missing", {"strategy": "median", "columns": ["amount"],
                                                  "group_by": ["segment"]})], set()),
    ("missing_mode", [("handle_missing", {"strategy": "mode", "columns": ["segment", "rate"]})], set()),
    ("missing_ffill", [("handle_missing", {"strategy": "ffill", "columns": ["amount", "segment"]})], set()),
    ("missing_bfill_order", [("handle_missing", {"strategy": "bfill", "columns": ["amount"],
                                                 "order_by": ["qty"], "group_by": ["segment"]})], set()),
    ("dups_first", [("drop_duplicates", {"subset": ["id"]})], set()),
    ("dups_last_order", [("drop_duplicates", {"subset": ["id"], "keep": "last", "order_by": ["qty"]})], set()),
    ("dups_none", [("drop_duplicates", {"subset": ["id", "segment"], "keep": "none"})], set()),
    ("text_basic", [("transform_text", {"columns": ["id", "name"], "steps": ["strip", "upper"]})], set()),
    ("text_replace_zfill", [("transform_text", {"columns": ["id"], "steps": [
        "strip", {"replace": {"pattern": "-", "repl": ""}}, {"zfill": 6}]})], set()),
    ("text_accents", [("transform_text", {"columns": ["name"], "steps": ["remove_accents", "collapse_spaces", "lower"]})],
     {"sql"}),
    ("text_regex", [("transform_text", {"columns": ["id"], "steps": [
        {"replace": {"pattern": "[^0-9]", "repl": "", "regex": True}}]})], {"sql"}),
    ("replace_keep", [("replace_values", {"columns": ["segment"], "mapping": {"A": "Alpha", "B": "Beta"}})], set()),
    ("replace_numeric_keys", [("replace_values", {"columns": ["qty"], "mapping": {"2": 20, "5": 50}})], set()),
    ("recode_default", [("replace_values", {"columns": ["qty"], "mapping": [[1, "low"], [2, "low"], [5, "high"]],
                                            "unmapped": "default", "default": "mid"})], set()),
    ("recode_null", [("replace_values", {"columns": ["segment"], "mapping": {"A": 1, "C": 3}, "unmapped": "null"})],
     set()),
    ("replace_substring", [("replace_values", {"columns": ["name"], "mapping": {"an": "AN"}, "match": "substring"})],
     set()),
    ("cast_numbers", [("cast_types", {"types": {"num_txt": "float", "qty": "float"}, "errors": "coerce"})], set()),
    ("cast_int", [("cast_types", {"types": {"num_txt": "int"}, "errors": "coerce"})], set()),
    ("cast_bool", [("cast_types", {"types": {"flag_txt": "bool"}, "errors": "coerce"})], set()),
    ("cast_dates", [("cast_types", {"types": {"date_txt": "datetime"}, "errors": "coerce"})], set()),
    ("cast_date_only", [("cast_types", {"types": {"date_txt": "date"}, "errors": "coerce"})], set()),
    ("cast_to_text", [("cast_types", {"types": {"qty": "str", "d": "str"}})], set()),
    ("cast_float_text", [("cast_types", {"types": {"amount": "str"}})], {"sql", "r"}),
    ("rename", [("rename_columns", {"mapping": {"id": "key", "amount": "amt"}})], set()),
    ("sort", [("sort_rows", {"by": ["segment", "amount"], "descending": [False, True]})], set()),
    ("sort_nulls_first", [("sort_rows", {"by": ["amount"], "nulls_last": False})], set()),
    ("row_index", [("sort_rows", {"by": ["qty"], "descending": True}),
                   ("add_row_index", {"name": "rid", "offset": 1})], set()),
    ("edit_cells", [("edit_cells", {"edits": [
        {"row": 1, "column": "amount", "old": None, "new": 75.5},
        {"row": 0, "column": "qty", "old": 1, "new": 10},
        {"row": 2, "column": "name", "old": None, "new": "Eva"},
        {"row": 2, "column": "d", "old": None, "new": "2024-03-01"},
        {"row": 4, "column": "segment", "old": "C", "new": None}]})], {"sql"}),
    ("derive", [("derive", {"expressions": {"total": "amount * qty", "share": "total / qty",
                                            "big": "total > 100", "label": "if_else(big, 'B', 'S')"}})], set()),
    ("one_hot", [("one_hot", {"columns": ["segment"], "prefix": "seg"})], set()),
    ("one_hot_bool", [("one_hot", {"columns": ["qty"], "drop_first": True, "dtype": "bool"})], set()),
    ("case_when", [("case_when", {"alias": "size", "rules": [
        {"when": "amount >= 100", "then": "large"},
        {"when": {"column": "amount", "op": ">", "value": 0}, "then": "medium"}], "default": "other"})], set()),
    ("flag", [("flag", {"where": "segment == 'A'", "alias": "is_a"})], set()),
    ("bins", [("bin_values", {"column": "amount", "edges": [-100, 0, 50, 100]})], set()),
    ("ratio", [("ratio", {"numerator": "amount", "denominator": "qty", "alias": "per_unit", "scale": 100})], set()),
    ("factor", [("apply_factor", {"column": "amount", "factor": "rate", "alias": "adj"})], set()),
    ("discount", [("discount_cashflow", {"amount": "amount", "rate": "rate", "periods": "qty", "alias": "pv"}),
                  ("discount_cashflow", {"amount": 100, "rate": 0.1, "periods": "qty", "alias": "pv_c",
                                         "method": "continuous"})], set()),
    ("clip", [("clip_values", {"column": "amount", "lower": 0, "upper": 60})], set()),
    ("math", [("math_transform", {"column": "amount", "function": "round", "digits": 1, "alias": "r"}),
              ("math_transform", {"column": "qty", "function": "power", "exponent": 2})], set()),
    ("normalize_keys", [("normalize_keys", {"columns": ["id"], "remove": "[^0-9A-Za-z]", "zfill": 5})], {"sql"}),
    ("normalize_keys_simple", [("normalize_keys", {"columns": ["id"], "remove_accents": False, "zfill": 5})], set()),
    ("date_parts", [("date_transform", {"column": "d", "operation": "part", "part": "quarter"}),
                    ("date_transform", {"column": "d", "operation": "month_end", "alias": "eom"}),
                    ("date_transform", {"column": "d", "operation": "add", "n": -2, "unit": "months", "alias": "m2"}),
                    ("date_transform", {"column": "d", "operation": "format", "fmt": "%Y%m", "alias": "period"})],
     set()),
    ("date_diff", [("date_transform", {"column": "d", "operation": "month_end", "alias": "eom"}),
                   ("date_diff", {"start": "d", "end": "eom", "alias": "days"}),
                   ("date_diff", {"start": "eom", "end": "d", "alias": "weeks", "unit": "weeks"})], set()),
    ("legacy_mix", [("remove_empty_cols", {"threshold": 0.5}), ("rename_column", {"old": "qty", "new": "q"}),
                    ("drop_columns", {"columns": ["flag_txt"]}), ("remove_n_rows", {"n": 1, "last": True}),
                    ("reorder_columns", {"columns": ["q"]})], set()),
    ("legacy_names", [("standardize_column_names", {}), ("keep_columns", {"columns": ["id", "date_txt"]})], set()),
    ("legacy_rows", [("clean_rows", {"remove_empty": False})], {"sql"}),
]
CASES = [c for c in CASES if c[2] is not None]
IDS = [c[0] for c in CASES]


@pytest.mark.parametrize("name,steps,unsupported", CASES, ids=IDS)
def test_engines_agree(data, name, steps, unsupported):
    pandas_result = run_engine(data, steps, "pandas").get_df()
    polars_result = run_engine(data, steps, "polars").get_df()
    assert isinstance(polars_result, pl.DataFrame)
    assert normalize(polars_result) == normalize(pandas_result)


@pytest.mark.parametrize("language", ["python", "pandas", "polars"])
@pytest.mark.parametrize("name,steps,unsupported", CASES, ids=IDS)
def test_generated_python_matches_engine(data, name, steps, unsupported, language):
    engine = "polars" if language == "polars" else "pandas"
    broom = run_engine(data, steps, engine)
    result, _ = run_python(broom, language, data)
    assert normalize(result) == normalize(broom.get_df())


@pytest.mark.parametrize("name,steps,unsupported", CASES, ids=IDS)
def test_r_translation(data, name, steps, unsupported):
    broom = run_engine(data, steps, "pandas")
    gen = generator(broom, "R")
    if "r" in unsupported:
        with pytest.raises(UntranslatableStepError):
            gen.generate_code()
    else:
        script = gen.render_script("data.csv")
        assert "TODO" not in script and "stop(" not in gen.generate_code()


@pytest.fixture(scope="module")
def mssql():
    from tests.sql_support import mssql_connection
    conn = mssql_connection()
    yield conn
    conn.close()


@pytest.mark.integration
@pytest.mark.parametrize("name,steps,unsupported", CASES, ids=IDS)
def test_generated_tsql_matches_engine(mssql, data, name, steps, unsupported):
    broom = run_engine(data, steps, "pandas")
    if "sql" in unsupported:
        with pytest.raises(UntranslatableStepError):
            generator(broom, "sql").generate_code()
        return
    tables, script = run_tsql(mssql, broom, data)
    assert bools_as_numbers(normalize(tables[0])) == bools_as_numbers(normalize(broom.get_df())), script


# ---------------------------------------------------------------------------
# Behaviour and validation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("make", [lambda d: d.copy(), pl.from_pandas], ids=["pandas", "polars"])
def test_validation_errors(data, make):
    df = make(data)
    b = Broom(df)
    with pytest.raises(ValueError, match="Columns not found"):
        b.filter_rows("missing_col > 1")
    with pytest.raises(ValueError, match="needs at least one"):
        b.select_columns()
    with pytest.raises(ValueError, match="requires numeric columns"):
        b.handle_missing("mean", columns=["segment"])
    with pytest.raises(ValueError, match="not compatible"):
        b.handle_missing("value", columns=["amount"], value="x")
    with pytest.raises(ValueError, match="requires text columns"):
        b.transform_text(["qty"], ["strip"])
    with pytest.raises(ValueError, match="must match the type"):
        b.replace_values(["qty"], {"1": "one"})
    with pytest.raises(ValueError, match="Cannot convert"):
        b.cast_types({"num_txt": "float"})
    with pytest.raises(ValueError, match="duplicated column names"):
        b.rename_columns({"id": "qty"})
    with pytest.raises(ValueError, match="would overwrite"):
        b.add_row_index(name="qty")
    with pytest.raises(ValueError, match="Unknown function"):
        b.derive({"x": "eval(qty)"})
    with pytest.raises(ValueError, match="strictly increasing"):
        b.bin_values("amount", [10, 5])
    with pytest.raises(ValueError, match="Invalid parameter"):
        b.sort_rows(["qty"], nulls_last="sometimes")
    # nothing was applied
    assert b.get_history() == []


def test_zero_division_policies(data):
    b = Broom(data.copy()).ratio("amount", "rate", "r")
    assert pd.isna(b.get_df()["r"].iloc[4])  # rate == 0 -> missing
    with pytest.raises(ZeroDivisionError):
        Broom(data.copy()).ratio("amount", "rate", "r", zero_division="error")
    with pytest.raises(ZeroDivisionError):
        Broom(pl.from_pandas(data)).ratio("amount", "rate", "r", zero_division="error")


def test_presets_record_their_own_step(data, tmp_path):
    b = Broom(data.copy()).discount_cashflow("amount", "rate", "qty", "pv").case_when(
        "sign", [{"when": "amount > 0", "then": 1}], default=0)
    assert [h["function"] for h in b.get_history()] == ["discount_cashflow", "case_when"]
    path = tmp_path / "p.json"
    b.save_pipeline(str(path))
    replay = Broom(pl.from_pandas(data))
    replay.run_pipeline(path=str(path))
    assert normalize(replay.get_df()) == normalize(b.get_df())


def test_step_back_after_catalog_ops(data):
    b = Broom(data.copy()).filter_rows("qty > 2").one_hot(["segment"])
    b.step_back()
    assert list(b.get_df().columns) == list(data.columns)
    assert len(b.get_df()) == 3


def test_empty_dataframe(data):
    empty = data.iloc[0:0]
    for make in (lambda d: d.copy(), pl.from_pandas):
        b = Broom(make(empty)).filter_rows("qty > 1").derive({"x": "qty * 2"}).sort_rows(["qty"]) \
            .drop_duplicates().handle_missing("mean", columns=["amount"])
        assert b.get_df().shape[0] == 0
