"""Validation operations (validate, reconcile) across engines and generated code."""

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
        "id": [1, 2, 2, 4, None, 6],
        "acc": ["a", "b", "b", "c", "a", "z"],
        "rate": [0.1, 1.5, np.nan, 0.3, 0.2, 0.05],
        "pd_model": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
        "pd_recalc": [0.1, 0.25, 0.3, np.nan, 0.5, 0.6000001],
        "start": pd.to_datetime(["2024-01-01", "2024-02-01", None, "2024-05-01", "2024-06-01", "2024-07-01"]),
        "end": pd.to_datetime(["2024-02-01", "2024-01-01", "2024-03-01", None, "2024-06-01", "2024-08-01"]),
        "code": ["AB12", "X", "AB99", None, "ab12", "CD34"],
        "month": [1, 2, 3, 2, 5, 6],
    })


@pytest.fixture
def datasets():
    return {
        "accounts": pd.DataFrame({"acc": ["a", "b", "c", None], "owner": ["x", "y", "z", "w"]}),
        "system_b": pd.DataFrame({"id": [1, 2, 4, 7], "pd_model": [0.1, 0.2, 0.41, 0.9],
                                  "acc": ["a", "B", "c", "z"]}),
    }


CHECKS = [
    {"type": "unique", "columns": ["id"]},
    {"type": "not_null", "columns": ["rate", "pd_recalc"]},
    {"type": "range", "column": "rate", "min": 0, "max": 1},
    {"type": "in_set", "column": "acc", "values": ["a", "b", "c"], "max_failed_pct": 20},
    {"type": "dtype", "column": "rate", "expected": "numeric"},
    {"type": "rule", "expr": "pd_model <= 0.5", "name": "pd_cap"},
    {"type": "temporal_order", "start": "start", "end": "end"},
    {"type": "monotonic", "column": "month", "order_by": ["start"]},
    {"type": "compare", "a": "pd_model", "b": "pd_recalc", "tolerance": 1e-6},
    {"type": "referential", "columns": ["acc"], "other": "accounts"},
    {"type": "completeness", "column": "pd_recalc", "threshold": 0.8},
]
REGEX = [{"type": "regex", "column": "code", "pattern": "[A-Z]{2}[0-9]{2}"}]

CASES = [
    ("flag", [("validate", {"checks": CHECKS})], set()),
    ("failures", [("validate", {"checks": CHECKS, "mode": "failures"})], set()),
    ("summary", [("validate", {"checks": CHECKS, "mode": "summary"})], set()),
    ("summary_grouped", [("validate", {"checks": CHECKS, "mode": "summary", "group_by": ["acc"]})], set()),
    ("report_output", [("validate", {"checks": CHECKS, "mode": "summary", "output": "report"}),
                       ("validate", {"checks": [{"type": "unique", "columns": ["acc", "id"]}], "mode": "flag",
                                     "prefix": "ok_"})], set()),
    ("regex", [("validate", {"checks": REGEX, "mode": "summary"})], {"sql"}),
    ("reconcile_detail", [("drop_duplicates", {"subset": ["id"]}), ("handle_missing", {"strategy": "drop_any",
                                                                                     "columns": ["id"]}),
                          ("reconcile", {"other": "system_b", "keys": ["id"], "compare": ["pd_model", "acc"],
                                         "tolerance": 0.005})], set()),
    ("reconcile_mismatches", [("drop_duplicates", {"subset": ["id"]}),
                              ("reconcile", {"other": "system_b", "keys": ["id"], "mode": "mismatches",
                                             "compare": ["pd_model"]})], set()),
    ("reconcile_summary", [("drop_duplicates", {"subset": ["id"]}),
                           ("reconcile", {"other": "system_b", "keys": ["id"], "compare": ["pd_model", "acc"],
                                          "tolerance": 0.05, "relative": True, "mode": "summary",
                                          "output": "recon"})], set()),
]
IDS = [c[0] for c in CASES]


def _derived(broom):
    return list(broom.pipeline.datasets.derived())


@pytest.mark.parametrize("name,steps,unsupported", CASES, ids=IDS)
def test_engines_agree(loans, datasets, name, steps, unsupported):
    a = run_engine(loans, steps, "pandas", datasets)
    b = run_engine(loans, steps, "polars", datasets)
    assert normalize(b.get_df()) == normalize(a.get_df())
    for alias in _derived(a):
        assert normalize(b.get_dataset(alias)) == normalize(a.get_dataset(alias))


@pytest.mark.parametrize("language", ["python", "pandas", "polars"])
@pytest.mark.parametrize("name,steps,unsupported", CASES, ids=IDS)
def test_generated_python_matches_engine(loans, datasets, name, steps, unsupported, language):
    engine = "polars" if language == "polars" else "pandas"
    broom = run_engine(loans, steps, engine, datasets)
    result, produced = run_python(broom, language, loans, datasets)
    assert normalize(result) == normalize(broom.get_df())
    for alias in _derived(broom):
        assert normalize(produced[alias]) == normalize(broom.get_dataset(alias))


@pytest.mark.parametrize("name,steps,unsupported", CASES, ids=IDS)
def test_r_translation(loans, datasets, name, steps, unsupported):
    broom = run_engine(loans, steps, "pandas", datasets)
    assert "TODO" not in generator(broom, "R").render_script("loans.csv")


@pytest.fixture(scope="module")
def mssql():
    from tests.sql_support import mssql_connection
    conn = mssql_connection()
    yield conn
    conn.close()


@pytest.mark.integration
@pytest.mark.parametrize("name,steps,unsupported", CASES, ids=IDS)
def test_generated_tsql_matches_engine(mssql, loans, datasets, name, steps, unsupported):
    broom = run_engine(loans, steps, "pandas", datasets)
    if "sql" in unsupported:
        with pytest.raises(UntranslatableStepError):
            generator(broom, "sql").generate_code()
        return
    tables, script = run_tsql(mssql, broom, loans, datasets)
    assert bools_as_numbers(normalize(tables[0])) == bools_as_numbers(normalize(broom.get_df())), script
    for table, alias in zip(tables[1:], _derived(broom)):
        assert bools_as_numbers(normalize(table)) == bools_as_numbers(normalize(broom.get_dataset(alias))), script


# ---------------------------------------------------------------------------
# Behaviour
# ---------------------------------------------------------------------------

def test_validation_does_not_modify_data_with_output(loans, datasets):
    b = run_engine(loans, [("validate", {"checks": CHECKS, "mode": "summary", "output": "report"})], "pandas",
                   datasets)
    pd.testing.assert_frame_equal(b.get_df(), loans)
    report = b.validation_results["report"]
    row = report.set_index("check").loc["unique_1"]
    assert row["n_failed"] == 2 and not row["passed"]
    assert report.set_index("check").loc["in_set_acc", "passed"]  # 1/6 failures <= 20 %
    assert report.set_index("check").loc["dtype_rate", "n_failed"] == 0
    compare = report.set_index("check").loc["compare_9"]
    assert compare["n_failed"] == 2 and compare["max_abs_diff"] == pytest.approx(0.05)


def test_validation_results_feed_later_steps(loans, datasets):
    b = run_engine(loans, [("validate", {"checks": CHECKS, "mode": "flag"}),
                           ("filter_rows", {"where": "chk_pd_cap and chk_unique_1"})], "pandas", datasets)
    assert b.get_df()["id"].tolist()[:2] == [1.0, 4.0] and len(b.get_df()) == 3  # null ids pass uniqueness


@pytest.mark.parametrize("make", [lambda d: d.copy(), pl.from_pandas], ids=["pandas", "polars"])
def test_validation_errors(loans, datasets, make):
    b = Broom(make(loans))
    with pytest.raises(ValueError, match="needs a 'type'"):
        b.validate([{"type": "magic"}])
    with pytest.raises(ValueError, match="Unknown keys"):
        b.validate([{"type": "not_null", "column": "rate", "colour": "red"}])
    with pytest.raises(ValueError, match="not registered"):
        b.validate([{"type": "referential", "columns": ["acc"], "other": "nope"}])
    with pytest.raises(ValueError, match="Duplicated check names"):
        b.validate([{"type": "not_null", "column": "rate"}, {"type": "not_null", "column": "rate"}])
    with pytest.raises(ValueError, match="group_by only applies"):
        b.validate([{"type": "not_null", "column": "rate"}], group_by=["acc"])
    b.add_dataset("system_b", make(datasets["system_b"]))
    with pytest.raises(ValueError, match="unique keys"):
        b.reconcile("system_b", ["id"])
    assert b.get_history() == []
