"""
databroom.core.execution (0.7.1): run_steps / preview_step, plus the registry
metadata interfaces use to build forms (Param.to_dict) and to label previews
(OperationSpec.row_local).
"""

import pandas as pd
import polars as pl
import pytest

from databroom import Broom
from databroom.core import guides, registry
from databroom.core.execution import (
    DEFAULT_SAMPLE_ROWS,
    StepExecutionError,
    preview_step,
    run_steps,
)

ENGINES = ["pandas", "polars"]


def frame(engine, rows=10):
    data = {
        "Name ": [f" Item {i} " for i in range(rows)],
        "amount": [float(i) if i % 3 else None for i in range(rows)],
        "group": ["a" if i % 2 else "b" for i in range(rows)],
    }
    df = pd.DataFrame(data)
    return pl.from_pandas(df) if engine == "polars" else df


STEPS = [
    {"function": "clean_columns", "args": [], "kwargs": {"remove_empty": False}},
    {"function": "filter_rows", "args": [], "kwargs": {"where": "amount > 2"}},
    {"function": "sort_rows", "args": [], "kwargs": {"by": ["amount"], "descending": True}},
]


# ---------------------------------------------------------------------------
# run_steps
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("engine", ENGINES)
def test_run_steps_matches_applying_each_step(engine):
    expected = Broom(frame(engine))
    for step in STEPS:
        expected.apply(step["function"], **step["kwargs"])

    result = run_steps(Broom(frame(engine)), STEPS)

    assert result.engine == engine
    assert [h["function"] for h in result.get_history()] == [s["function"] for s in STEPS]
    pd.testing.assert_frame_equal(result.to_pandas(), expected.to_pandas())


@pytest.mark.parametrize("until, functions", [
    (0, []),
    (1, ["clean_columns"]),
    (2, ["clean_columns", "filter_rows"]),
    (None, ["clean_columns", "filter_rows", "sort_rows"]),
    (99, ["clean_columns", "filter_rows", "sort_rows"]),
])
def test_run_steps_until_uses_slice_semantics(until, functions):
    broom = run_steps(Broom(frame("pandas")), STEPS, until=until)
    assert [h["function"] for h in broom.get_history()] == functions


def test_run_steps_skips_disabled_steps():
    steps = [dict(STEPS[0]), dict(STEPS[1], enabled=False), dict(STEPS[2], enabled=True)]
    broom = run_steps(Broom(frame("pandas")), steps)
    assert [h["function"] for h in broom.get_history()] == ["clean_columns", "sort_rows"]
    assert len(broom.get_df()) == 10  # the filter did not run


def test_run_steps_reports_the_failing_step_index():
    steps = [STEPS[0], {"function": "rename_columns", "kwargs": {"mapping": {"missing": "x"}}}]
    with pytest.raises(StepExecutionError) as info:
        run_steps(Broom(frame("pandas")), steps)
    assert info.value.index == 1
    assert info.value.function == "rename_columns"
    assert "missing" in info.value.message
    assert str(info.value).startswith("Step 2 (rename_columns):")


@pytest.mark.parametrize("bad, text", [
    ({"function": "no_such_operation"}, "not available"),
    ({"kwargs": {}}, "'function'"),
    ({"function": "sort_rows", "args": "x"}, "'args' must be a list"),
    ("not a step", "'function'"),
])
def test_run_steps_rejects_malformed_or_unknown_steps(bad, text):
    with pytest.raises(StepExecutionError, match=text) as info:
        run_steps(Broom(frame("pandas")), [STEPS[0], bad])
    assert info.value.index == 1


def test_run_steps_accepts_legacy_positional_args():
    broom = run_steps(Broom(frame("pandas")), [{"function": "rename_column", "args": ["group", "team"]}])
    assert "team" in broom.get_df().columns


# ---------------------------------------------------------------------------
# preview_step
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("engine", ENGINES)
def test_preview_uses_the_first_rows_and_leaves_the_broom_untouched(engine):
    broom = Broom(frame(engine, rows=50))
    before = broom.to_pandas().copy()

    preview = preview_step(broom, "filter_rows", kwargs={"where": "amount > 2"}, sample_rows=10)

    assert preview.total_rows == 50
    assert preview.sample_rows == 10
    assert preview.sampled and preview.row_local and not preview.approximate
    expected = before.head(10)
    expected = expected[expected["amount"] > 2].reset_index(drop=True)
    got = preview.df.to_pandas() if engine == "polars" else preview.df.reset_index(drop=True)
    pd.testing.assert_frame_equal(got, expected, check_dtype=False)
    # nothing recorded or changed
    assert broom.get_history() == []
    pd.testing.assert_frame_equal(broom.to_pandas(), before)


def test_preview_returns_the_normalized_step():
    preview = preview_step(frame("pandas"), "sort_rows", kwargs={"by": "amount"})
    assert preview.step == {"function": "sort_rows", "args": [], "kwargs": {"by": ["amount"]}}
    assert preview.row_local is False
    assert not preview.sampled and not preview.approximate  # 10 rows < default sample
    assert DEFAULT_SAMPLE_ROWS == 1000


def test_preview_of_a_global_operation_on_a_sample_is_approximate():
    preview = preview_step(frame("pandas", rows=30), "drop_duplicates", kwargs={"subset": ["group"]},
                           sample_rows=5)
    assert preview.sampled and preview.approximate


def test_preview_validates_like_apply():
    with pytest.raises(registry.OperationError):
        preview_step(frame("pandas"), "rename_columns", kwargs={"mapping": {"missing": "x"}})
    with pytest.raises(registry.OperationError):
        preview_step(frame("pandas"), "no_such_operation")
    with pytest.raises(ValueError):
        preview_step(frame("pandas"), "sort_rows", kwargs={"by": "amount"}, sample_rows=0)


def test_preview_with_output_returns_the_stored_result():
    broom = Broom(frame("pandas"))
    preview = preview_step(broom, "aggregate", kwargs={
        "aggs": [{"column": "amount", "func": "sum", "alias": "total"}],
        "group_by": ["group"], "output": "totals"})
    assert preview.output == "totals"
    assert list(preview.df.columns) == ["group", "total"]
    assert "totals" not in broom.datasets


def test_preview_can_reference_source_datasets_of_the_broom():
    broom = Broom(frame("pandas"))
    broom.add_dataset("groups", pd.DataFrame({"group": ["a", "b"], "label": ["A", "B"]}))
    preview = preview_step(broom, "join", kwargs={"other": "groups", "on": ["group"], "how": "left"})
    assert "label" in preview.df.columns


# ---------------------------------------------------------------------------
# Registry metadata for interfaces
# ---------------------------------------------------------------------------

def test_param_description_includes_form_metadata():
    for spec in registry.all_operations():
        for described, param in zip(spec.describe()["params"], spec.params):
            assert {"min", "max", "must_exist", "ui"} <= set(described)
            assert described["min"] == param.min and described["max"] == param.max
            assert described["ui"] == param.ui


def test_describe_exposes_row_local():
    described = {spec.name: spec.describe() for spec in registry.all_operations()}
    assert described["filter_rows"]["row_local"] is True
    assert described["rename_columns"]["row_local"] is True
    assert described["remove_empty_rows"]["row_local"] is True
    for name in ("sort_rows", "drop_duplicates", "aggregate", "window", "remove_empty_cols", "one_hot",
                 "handle_missing", "join", "concat", "validate"):
        assert described[name]["row_local"] is False, name


def _row_local_cases():
    cases = []
    for spec in registry.all_operations():
        if not spec.row_local:
            continue
        guide = guides.get_guide(spec.name)
        for scenario in (guide.scenarios if guide else []):
            if not scenario.fails:
                cases.append(pytest.param(spec.name, scenario.params, id=f"{spec.name}-{scenario.label}"))
    return cases


@pytest.mark.parametrize("name, params", _row_local_cases())
def test_row_local_operations_give_the_same_rows_on_a_sample(name, params):
    """Running a row-local op on the first k rows gives the first rows of the full result."""
    guide = guides.get_guide(name)
    data = guide.frame()
    k = max(1, len(data) // 2)
    full = Broom(data.copy()).apply(name, **params).get_df()
    sample = preview_step(data, name, kwargs=params, sample_rows=k).df
    assert list(sample.columns) == list(full.columns)
    head = full.head(len(sample)).reset_index(drop=True)
    pd.testing.assert_frame_equal(sample.reset_index(drop=True), head,
                                  check_dtype=False, check_categorical=False)
