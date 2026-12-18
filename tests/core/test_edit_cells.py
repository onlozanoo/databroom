"""edit_cells: manual cell edits identified by row position and the value they replace (D1)."""

import datetime as dt

import numpy as np
import pandas as pd
import polars as pl
import pytest

from databroom import Broom
from databroom.core import registry
from databroom.core.execution import StepExecutionError, run_steps
from databroom.core.ops.editing import cell_parser, cell_value, parse_cell_text
from databroom.core.pipeline_io import load_pipeline, save_pipeline
from databroom.generators.base import UntranslatableStepError
from tests.codegen_support import generator, normalize, run_engine, run_python

ENGINES = [lambda d: d.copy(), pl.from_pandas]
ENGINE_IDS = ["pandas", "polars"]


@pytest.fixture
def data():
    return pd.DataFrame({
        "i": [1, 2, 3],
        "f": [1.5, np.nan, 3.0],
        "t": ["a", None, "c"],
        "b": [True, False, True],
        "d": pd.to_datetime(["2024-01-31", "2024-02-01 10:30", None], format="ISO8601"),
    })


def edit(row, column, old, new):
    return {"row": row, "column": column, "old": old, "new": new}


EDITS = [edit(1, "i", 2, 20), edit(1, "f", None, 9.5), edit(2, "d", None, "2024-05-05"),
         edit(0, "t", "a", None), edit(1, "b", False, True), edit(1, "d", "2024-02-01T10:30:00", "2024-02-02 08:15")]


@pytest.mark.parametrize("make", ENGINES, ids=ENGINE_IDS)
def test_edits_change_only_the_given_cells(data, make):
    result = normalize(Broom(make(data)).edit_cells(EDITS).get_df())
    assert result[1] == [
        [1.0, 1.5, None, True, dt.datetime(2024, 1, 31)],
        [20.0, 9.5, None, True, dt.datetime(2024, 2, 2, 8, 15)],
        [3.0, 3.0, "c", True, dt.datetime(2024, 5, 5)],
    ]


@pytest.mark.parametrize("make", ENGINES, ids=ENGINE_IDS)
def test_types_are_kept(data, make):
    df = Broom(make(data)).edit_cells([edit(0, "i", 1, 7), edit(0, "t", "a", "z")]).get_df()
    if isinstance(df, pl.DataFrame):
        assert df.schema["i"] == pl.Int64 and df.schema["t"] == pl.String
    else:
        assert df["i"].dtype == np.int64 and df["f"].dtype == np.float64
        assert df["d"].dtype.kind == "M"


def test_null_in_integer_column():
    # pandas has no missing value for int64: the column becomes float (as when reading a CSV with blanks);
    # polars keeps Int64 with a null. The values are the same.
    df = pd.DataFrame({"i": [1, 2]})
    pandas_df = Broom(df.copy()).edit_cells([edit(0, "i", 1, None)]).get_df()
    polars_df = Broom(pl.from_pandas(df)).edit_cells([edit(0, "i", 1, None)]).get_df()
    assert pandas_df["i"].dtype == np.float64 and polars_df.schema["i"] == pl.Int64
    assert normalize(pandas_df) == normalize(polars_df)


@pytest.mark.parametrize("make", ENGINES, ids=ENGINE_IDS)
def test_category_column_accepts_new_values(make):
    df = pd.DataFrame({"c": pd.Categorical(["x", "y", "x"])})
    result = Broom(make(df)).edit_cells([edit(1, "c", "y", "new"), edit(2, "c", "x", None)]).get_df()
    assert normalize(result)[1] == [["x"], ["new"], [None]]


def test_polars_date_column():
    df = pl.DataFrame({"d": [dt.date(2024, 1, 1), None]})
    result = Broom(df).edit_cells([edit(1, "d", None, "2024-02-29"), edit(0, "d", "2024-01-01", None)]).get_df()
    assert result.schema["d"] == pl.Date and result["d"].to_list() == [None, dt.date(2024, 2, 29)]
    with pytest.raises(ValueError, match="dates without time"):
        Broom(df).edit_cells([edit(1, "d", None, "2024-02-29 10:00")])


@pytest.mark.parametrize("make", ENGINES, ids=ENGINE_IDS)
def test_the_value_must_still_be_there(data, make):
    with pytest.raises(ValueError, match=r"row 2, column 'f' holds 3\.0, expected 4\.0 \(the data changed"):
        Broom(make(data)).edit_cells([edit(2, "f", 4.0, 1.0)])
    with pytest.raises(ValueError, match="holds null, expected 'b'"):
        Broom(make(data)).edit_cells([edit(1, "t", "b", "x")])
    with pytest.raises(ValueError, match="holds 'a', expected null"):
        Broom(make(data)).edit_cells([edit(0, "t", None, "x")])
    with pytest.raises(ValueError, match="row 7 does not exist"):
        Broom(make(data)).edit_cells([edit(7, "i", 1, 2)])


def test_mismatch_messages_are_identical(data):
    messages = []
    for make in ENGINES:
        for edits in ([edit(0, "d", "2024-01-30", None)], [edit(1, "b", True, False)], [edit(0, "i", 2, 3)]):
            with pytest.raises(ValueError) as info:
                Broom(make(data)).edit_cells(edits)
            messages.append(str(info.value))
    assert messages[:3] == messages[3:]
    assert "holds '2024-01-31T00:00:00', expected '2024-01-30T00:00:00'" in messages[0]


@pytest.mark.parametrize("make", ENGINES, ids=ENGINE_IDS)
@pytest.mark.parametrize("edits,message", [
    ([], "cannot be empty"),
    ([{"row": 0, "column": "i"}], "keys row, column, old and new"),
    ([edit(-1, "i", 1, 2)], "position >= 0"),
    ([edit(True, "i", 1, 2)], "position >= 0"),
    ([edit(0, "i", 1, 2), edit(0, "i", 1, 3)], "edited twice"),
    ([edit(0, "i", 1, [2])], "must be a number, text"),
    ([edit(0, "zz", 1, 2)], "Columns not found"),
    ([edit(0, "i", 1, 2.5)], "not a whole number"),
    ([edit(0, "i", 1, "2")], "not a whole number"),
    ([edit(0, "f", 1.5, "x")], "not a number"),
    ([edit(0, "t", "a", 5)], "not text"),
    ([edit(0, "b", True, "yes")], "not true or false"),
    ([edit(0, "d", "2024-01-31", 5)], "not an ISO date"),
    ([edit(0, "d", "2024-01-31", "31/01/2024")], "not an ISO date"),
])
def test_validation(data, make, edits, message):
    with pytest.raises(ValueError, match=message):
        Broom(make(data)).edit_cells(edits)


def test_time_zone_columns_are_rejected():
    df = pd.DataFrame({"d": pd.to_datetime(["2024-01-01"]).tz_localize("UTC")})
    with pytest.raises(ValueError, match="time zone"):
        Broom(df).edit_cells([edit(0, "d", "2024-01-01", None)])


def test_integral_floats_are_accepted_for_integer_columns(data):
    assert Broom(data).edit_cells([edit(0, "i", 1.0, 5.0)]).get_df()["i"].tolist() == [5, 2, 3]


def test_spec():
    spec = registry.get("edit_cells")
    assert spec.category == "cleaning" and not spec.row_local
    assert spec.param("edits").kind == "list"


# ---------------------------------------------------------------------------
# Code generation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("language", ["python", "pandas", "polars"])
def test_generated_python_matches(data, language):
    broom = run_engine(data, [("edit_cells", {"edits": EDITS})], "polars" if language == "polars" else "pandas")
    result, _ = run_python(broom, language, data)
    assert normalize(result) == normalize(broom.get_df())


@pytest.mark.parametrize("language", ["pandas", "polars"])
def test_generated_python_checks_the_old_value(data, language):
    broom = run_engine(data, [("edit_cells", {"edits": [edit(0, "i", 1, 5)]})], "pandas")
    changed = data.assign(i=[9, 2, 3])
    with pytest.raises(ValueError, match="holds 9, expected 1"):
        run_python(broom, language, changed)


def test_r_code(data):
    broom = run_engine(data, [("edit_cells", {"edits": EDITS})], "pandas")
    code = generator(broom, "R").render_script("data.csv")
    assert "db_edit_cells <- function" in code and "db_parse_iso <- function" in code
    assert 'db_edit_cells("i", c(2L), c(2L), c(20L))' in code
    assert 'db_edit_cells("f", c(2L), c(NA), c(9.5))' in code
    assert 'db_edit_cells("t", c(1L), c("a"), c(NA))' in code
    assert 'db_edit_cells("d", c(3L, 2L), db_parse_iso(c(NA_character_, "2024-02-01T10:30:00")), ' \
           'db_parse_iso(c("2024-05-05", "2024-02-02 08:15")))' in code


def test_tsql_is_untranslatable(data):
    broom = run_engine(data, [("edit_cells", {"edits": EDITS})], "pandas")
    with pytest.raises(UntranslatableStepError, match="no stable row order"):
        generator(broom, "sql").generate_code()


# ---------------------------------------------------------------------------
# Pipelines and history
# ---------------------------------------------------------------------------

def test_pipeline_roundtrip(data, tmp_path):
    broom = Broom(data.copy()).edit_cells(EDITS)
    path = tmp_path / "p.json"
    save_pipeline(broom.get_history(), str(path))
    steps = load_pipeline(str(path))
    assert steps[-1]["function"] == "edit_cells"
    again = run_steps(Broom(data.copy()), steps)
    assert normalize(again.get_df()) == normalize(broom.get_df())


def test_earlier_change_stops_the_step(data):
    steps = [{"function": "sort_rows", "args": [], "kwargs": {"by": ["i"], "descending": True}},
             {"function": "edit_cells", "args": [], "kwargs": {"edits": [edit(0, "i", 3, 30)]}}]
    run_steps(Broom(data.copy()), steps)
    steps[0]["kwargs"]["descending"] = False
    with pytest.raises(StepExecutionError) as info:
        run_steps(Broom(data.copy()), steps)
    assert info.value.index == 1 and "holds 1, expected 3" in str(info.value)


# ---------------------------------------------------------------------------
# Helpers for interfaces
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("make", ENGINES, ids=ENGINE_IDS)
def test_cell_value(data, make):
    df = make(data)
    assert [cell_value(df, 0, c) for c in data.columns] == [1, 1.5, "a", True, "2024-01-31"]
    assert [cell_value(df, 1, c) for c in data.columns] == [2, None, None, False, "2024-02-01T10:30:00"]
    assert cell_value(df, 2, "d") is None
    assert all(type(v) in (int, float, str, bool) for v in [cell_value(df, 0, c) for c in data.columns])
    with pytest.raises(ValueError, match="does not exist"):
        cell_value(df, 3, "i")


def test_cell_value_round_trips_floats():
    df = pd.DataFrame({"f": [0.1 + 0.2, 1 / 3]})
    edits = [edit(r, "f", cell_value(df, r, "f"), 0.0) for r in range(2)]
    assert Broom(df).edit_cells(edits).get_df()["f"].tolist() == [0.0, 0.0]


@pytest.mark.parametrize("make", ENGINES, ids=ENGINE_IDS)
@pytest.mark.parametrize("column,text,value", [
    ("i", " 42 ", 42), ("i", "-3", -3), ("i", "7.0", 7), ("i", "1e3", 1000), ("i", "", None),
    ("f", "2.25", 2.25), ("f", "-1e-3", -0.001), ("f", "  ", None), ("f", "nan", None),
    ("t", " keep spaces ", " keep spaces "), ("t", "", None),
    ("b", "yes", True), ("b", "FALSE", False), ("b", "0", False),
    ("d", "2024-03-01", "2024-03-01"), ("d", "2024-03-01 08:00", "2024-03-01T08:00:00"),
    ("d", "2024-03-01T08:00:30", "2024-03-01T08:00:30"),
])
def test_parse_cell_text(data, make, column, text, value):
    assert parse_cell_text(make(data), column, text) == value


@pytest.mark.parametrize("column,text,message", [
    ("i", "2.5", "not a whole number"), ("i", "abc", "not a whole number"),
    ("f", "3,5", "use a dot as the decimal separator"), ("f", "x", "not a number"), ("f", "inf", "finite"),
    ("b", "maybe", "not true or false"),
    ("d", "31/01/2024", "not a date"), ("d", "2024-01-01T00:00:00+01:00", "time zone"),
])
def test_parse_cell_text_errors(data, column, text, message):
    for make in ENGINES:
        with pytest.raises(ValueError, match=message):
            parse_cell_text(make(data), column, text)


def test_parsed_values_are_accepted_by_edit_cells(data):
    for make in ENGINES:
        df = make(data)
        edits = [edit(0, c, cell_value(df, 0, c), parse_cell_text(df, c, text))
                 for c, text in [("i", "8"), ("f", "0.5"), ("t", "q"), ("b", "no"), ("d", "2025-01-01 12:00")]]
        out = Broom(df).edit_cells(edits).get_df()
        assert [cell_value(out, 0, c) for c in data.columns] == [8, 0.5, "q", False, "2025-01-01T12:00:00"]


def test_cell_parser_reads_the_type_once(data):
    parse = cell_parser(data, "i")
    assert parse.category == "integer" and [parse("1"), parse(""), parse("2.0")] == [1, None, 2]
    assert cell_parser(data, "t").category == "text" and cell_parser(data, "d").category == "datetime"
    with pytest.raises(ValueError, match="Columns not found"):
        cell_parser(data, "zz")
