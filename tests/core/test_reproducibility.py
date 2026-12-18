"""
Core 0.8.0 closing criterion: states are rebuilt and modified from the API, reproducibly.

One history that uses every 0.8 feature (a manual cell edit, a join with a snapshot, history edits)
must give the same data whichever way it is rebuilt: step by step, resumed from a kept state, from a
saved pipeline file, and by the generated pandas / polars scripts run as separate programs.
"""

import ast
import os
import re
import subprocess
import sys

import pandas as pd
import pytest

from databroom import Broom
from databroom.core import history, registry
from databroom.core.execution import StepExecutionError, check_steps, run_steps
from databroom.core.snapshots import write_snapshot
from databroom.generators.base import CodeGenerator

ORDERS = pd.DataFrame({
    "order": [1, 2, 3, 4, 5, 6],
    "client": [10, 20, 10, 30, 20, 10],
    "amount": [5.0, 7.5, 1.0, 2.0, 9.0, 4.0],
})
CLIENTS = pd.DataFrame({"client": [10, 20, 30], "name": ["Ana", "Luis", "Eva"]})

STEPS = [
    {"id": "e", "function": "edit_cells", "args": [], "kwargs": {
        "edits": [{"row": 2, "column": "amount", "old": 1.0, "new": 6.0}]}},
    {"id": "j", "function": "join", "args": [], "kwargs": {"other": "clients", "on": ["client"], "validate": "m:1"}},
    {"id": "f", "function": "filter_rows", "args": [], "kwargs": {"where": "amount > 3"}},
    {"id": "s", "function": "sort_rows", "args": [], "kwargs": {"by": ["amount"], "descending": True}},
]
EXPECTED = pd.DataFrame({
    "order": [5, 2, 3, 1, 6],
    "client": [20, 20, 10, 10, 10],
    "amount": [9.0, 7.5, 6.0, 5.0, 4.0],
    "name": ["Luis", "Luis", "Ana", "Ana", "Ana"],
})


@pytest.fixture
def files(tmp_path):
    orders = tmp_path / "orders.csv"
    ORDERS.to_csv(orders, index=False)
    snapshot = write_snapshot(CLIENTS, str(tmp_path / "clients.parquet"))
    return orders, snapshot


def _broom(orders, engine):
    return Broom.from_csv(str(orders), engine=engine)


def _data(broom):
    return broom.to_pandas().reset_index(drop=True)


def _same(actual, expected=EXPECTED):
    pd.testing.assert_frame_equal(actual.reset_index(drop=True), expected, check_dtype=False)


@pytest.mark.parametrize("engine", ["pandas", "polars"])
def test_every_state_is_rebuilt_from_the_source(files, engine):
    orders, snapshot = files
    full = run_steps(_broom(orders, engine), STEPS, datasets={"clients": snapshot})
    assert full.engine == engine
    _same(_data(full))
    assert [h["function"] for h in full.get_history()] == [s["function"] for s in STEPS]
    # each intermediate state, resumed to the end, gives the same data
    for k in range(len(STEPS) + 1):
        kept = run_steps(_broom(orders, engine), STEPS, until=k, datasets={"clients": snapshot})
        _same(_data(run_steps(kept, STEPS, start=k)))


EDITS = [
    ("insert", lambda s: history.insert_step(s, 2, {"function": "drop_duplicates", "kwargs": {"subset": ["client"]}})),
    ("move", lambda s: history.move_step(s, 3, 2)),
    ("disable", lambda s: history.set_enabled(s, 2, False)),
    ("replace", lambda s: history.replace_step(s, 2, {"function": "filter_rows", "kwargs": {"where": "amount > 5"}})),
    ("remove", lambda s: history.remove_step(s, 0)),
]


@pytest.mark.parametrize("engine", ["pandas", "polars"])
@pytest.mark.parametrize("name, edit", EDITS, ids=[name for name, _ in EDITS])
def test_a_modified_history_resumes_like_a_full_rebuild(files, engine, name, edit):
    orders, snapshot = files
    change = edit(STEPS)
    kept = run_steps(_broom(orders, engine), STEPS, until=change.first_affected, datasets={"clients": snapshot})
    resumed = run_steps(kept, change.steps, start=change.first_affected)
    rebuilt = run_steps(_broom(orders, engine), change.steps, datasets={"clients": snapshot})
    pd.testing.assert_frame_equal(_data(resumed), _data(rebuilt))
    assert [h["function"] for h in resumed.get_history()] == [
        s["function"] for s in change.steps if s.get("enabled", True)]


def test_a_history_change_that_breaks_a_later_step_is_reported(files):
    orders, snapshot = files
    broom = run_steps(_broom(orders, "pandas"), [], datasets={"clients": snapshot})
    # renaming the key before the join: the join (index 2) is the first step that fails
    change = history.insert_step(STEPS, 1, {"function": "rename_columns", "kwargs": {"mapping": {"client": "id"}}})
    report = check_steps(broom, change.steps)
    assert [c.status for c in report.steps] == ["ok", "ok", "error", "not_run", "not_run"]
    assert report.first_error == 2
    # and a cell that no longer holds the recorded value makes edit_cells fail, never edit another value
    moved = history.insert_step(STEPS, 0, {"function": "sort_rows", "kwargs": {"by": ["amount"]}})
    assert check_steps(broom, moved.steps).first_error == 1
    with pytest.raises(StepExecutionError, match="expected 1.0"):
        run_steps(_broom(orders, "pandas"), moved.steps, datasets={"clients": snapshot})


@pytest.mark.parametrize("engine", ["pandas", "polars"])
def test_a_saved_pipeline_reproduces_the_state(files, tmp_path, engine):
    orders, snapshot = files
    broom = run_steps(_broom(orders, engine), STEPS, datasets={"clients": snapshot})
    path = tmp_path / "pipeline.json"
    broom.save_pipeline(str(path))

    again = _broom(orders, engine)
    again.run_pipeline(path=str(path))
    pd.testing.assert_frame_equal(_data(again), _data(broom))

    # the snapshot is checked by its SHA-256: a changed file is refused
    write_snapshot(CLIENTS.assign(name="X"), snapshot.path)
    with pytest.raises(registry.OperationError, match="clients"):
        _broom(orders, engine).run_pipeline(path=str(path))


@pytest.mark.parametrize("language", ["pandas", "polars"])
def test_the_generated_script_gives_the_same_data(files, tmp_path, language):
    orders, snapshot = files
    broom = run_steps(_broom(orders, "pandas"), STEPS, datasets={"clients": snapshot})
    generator = CodeGenerator(language)
    generator.load_history(broom.get_history(), broom.pipeline.datasets.sources())
    script = generator.render_script(data_filename=orders.as_posix())
    out = (tmp_path / "out.parquet").as_posix()
    save = 'df_cleaned.to_pandas().to_parquet' if language == "polars" else "df_cleaned.to_parquet"
    path = tmp_path / "script.py"
    path.write_text(script + f"\n{save}({out!r})\n", encoding="utf-8")
    result = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, cwd=tmp_path,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})  # polars prints box drawing
    assert result.returncode == 0, result.stderr
    _same(pd.read_parquet(out))


@pytest.mark.parametrize("language", ["python", "pandas", "polars", "r"])
def test_paths_are_written_as_valid_string_literals(language):
    # Windows paths (\U...), quotes and accents used to be pasted between quotes as they were
    path = 'C:\\Users\\José\\O\'Brien "data"\\clients.parquet'
    data = "C:\\Users\\ana\\orders.csv"
    broom = Broom(ORDERS.copy())
    broom.pipeline.datasets.add("clients", CLIENTS.copy(),
                                source={"path": path, "file_type": "parquet", "read_options": {}})
    broom.join("clients", on=["client"], validate="m:1")
    generator = CodeGenerator(language)
    generator.load_history(broom.get_history(), broom.pipeline.datasets.sources())
    script = generator.render_script(data_filename=data)
    literals = re.findall(r'"C:(?:[^"\\]|\\.)*"', script)
    # the same escapes mean the same text in Python and R string literals
    assert [ast.literal_eval(text) for text in literals] == [data, path]
    assert "José" in script
    if language != "r":
        compile(script, "script.py", "exec")
