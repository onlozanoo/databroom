"""Acceptance: every item of the 44-operation dictionary runs, on both engines, and exports."""

import pandas as pd
import polars as pl
import pytest

import databroom
from databroom.core import catalog, registry
from tests.codegen_support import normalize, run_python

ITEMS = catalog.items()


def test_catalog_has_44_items_in_order():
    assert [i.number for i in ITEMS] == list(range(1, 45))
    assert len(databroom.catalog()) == 44


@pytest.mark.parametrize("item", ITEMS, ids=[f"{i.number:02d}" for i in ITEMS])
def test_item_operations_exist(item):
    for op in item.operations:
        if "." in op:  # Broom API methods (I/O)
            cls, method = op.split(".")
            assert hasattr(databroom.Broom, method), op
        else:
            assert registry.exists(op), op


@pytest.mark.parametrize("item", [i for i in ITEMS if i.steps], ids=[f"{i.number:02d}" for i in ITEMS if i.steps])
def test_item_example_runs_on_both_engines_and_exports(item):
    pandas_broom = catalog.run_example(item, "pandas")
    polars_broom = catalog.run_example(item, "polars")
    assert normalize(polars_broom.get_df()) == normalize(pandas_broom.get_df())
    for language in ("python", "pandas", "polars"):
        broom = polars_broom if language == "polars" else pandas_broom
        result, _ = run_python(broom, language, catalog.demo_data(), catalog.demo_datasets())
        assert normalize(result) == normalize(broom.get_df()), language


def test_coverage_matrix_is_complete():
    rows = catalog.coverage()
    assert len(rows) == 44
    for row in rows:
        if row["resolution"] == "io":
            continue
        assert row["pandas_engine"] == "ok" and row["polars_engine"] == "ok"
        assert row["python"] == "ok" and row["pandas"] == "ok" and row["polars"] == "ok"


def test_io_items(tmp_path):
    df = catalog.demo_data()
    broom = databroom.Broom(df)
    for ext in ("csv", "xlsx", "json", "parquet"):
        path = str(tmp_path / f"out.{ext}")
        broom.save(path)
        assert databroom.Broom.from_file(path).get_df().shape[0] == len(df)
    df.to_pickle(tmp_path / "data.pkl")
    assert databroom.Broom.from_pickle(str(tmp_path / "data.pkl"), trust_pickle=True).get_df().shape == df.shape
