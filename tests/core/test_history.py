"""
databroom.core.history (0.8.0): editing a list of steps, and the reproducibility
of the states it keeps valid (resuming with run_steps(start=first_affected)
gives the same result as running every step again from the source).
"""

import copy

import pandas as pd
import polars as pl
import pytest

from databroom import Broom
from databroom.core import history
from databroom.core.execution import run_steps
from databroom.core.history import HistoryError

STEPS = [
    {"id": "s1", "function": "clean_columns", "args": [], "kwargs": {"remove_empty": False}},
    {"id": "s2", "function": "filter_rows", "args": [], "kwargs": {"where": "amount > 2"}},
    {"id": "s3", "function": "sort_rows", "args": [], "kwargs": {"by": ["amount"], "descending": True}},
    {"id": "s4", "function": "rename_columns", "args": [], "kwargs": {"mapping": {"group": "team"}}},
]


def frame(engine="pandas", rows=12):
    df = pd.DataFrame({
        "Name ": [f" Item {i} " for i in range(rows)],
        "amount": [float(i) if i % 3 else None for i in range(rows)],
        "group": ["a" if i % 2 else "b" for i in range(rows)],
    })
    return pl.from_pandas(df) if engine == "polars" else df


def ids(steps):
    return [step["id"] for step in steps]


# ---------------------------------------------------------------------------
# Edits
# ---------------------------------------------------------------------------

def test_edits_never_change_the_given_list():
    original = copy.deepcopy(STEPS)
    history.insert_step(STEPS, 1, {"function": "drop_duplicates"})
    history.replace_step(STEPS, 1, {"function": "filter_rows", "kwargs": {"where": "amount > 5"}})
    history.move_step(STEPS, 0, 3)
    history.set_enabled(STEPS, 2, False)
    history.remove_step(STEPS, 0)
    history.truncate(STEPS, 1)
    assert STEPS == original


def test_returned_steps_are_copies():
    change = history.set_enabled(STEPS, 0, False)
    change.steps[1]["kwargs"]["where"] = "changed"
    assert STEPS[1]["kwargs"]["where"] == "amount > 2"


@pytest.mark.parametrize("index, expected", [
    (0, ["new", "s1", "s2", "s3", "s4"]),
    (2, ["s1", "s2", "new", "s3", "s4"]),
    (4, ["s1", "s2", "s3", "s4", "new"]),
])
def test_insert_step(index, expected):
    change = history.insert_step(STEPS, index, {"id": "new", "function": "drop_duplicates"})
    assert ids(change.steps) == expected
    assert change.first_affected == index
    assert change.changed


def test_replace_step_keeps_metadata_and_enabled():
    steps = history.set_enabled(STEPS, 1, False).steps
    change = history.replace_step(steps, 1, {"function": "filter_rows", "kwargs": {"where": "amount > 5"}})
    step = change.steps[1]
    assert step == {"id": "s2", "function": "filter_rows", "args": [], "kwargs": {"where": "amount > 5"},
                    "enabled": False}
    assert change.first_affected == 1


def test_replace_with_the_same_step_changes_nothing():
    change = history.replace_step(STEPS, 2, {"function": "sort_rows", "kwargs": STEPS[2]["kwargs"]})
    assert change.first_affected == len(STEPS)
    assert not change.changed


@pytest.mark.parametrize("index, to, expected, first", [
    (0, 2, ["s2", "s3", "s1", "s4"], 0),
    (3, 1, ["s1", "s4", "s2", "s3"], 1),
    (2, 3, ["s1", "s2", "s4", "s3"], 2),
    (1, 1, ["s1", "s2", "s3", "s4"], 4),
])
def test_move_step(index, to, expected, first):
    change = history.move_step(STEPS, index, to)
    assert ids(change.steps) == expected
    assert change.first_affected == first


def test_set_enabled():
    change = history.set_enabled(STEPS, 2, False)
    assert change.steps[2]["enabled"] is False
    assert change.first_affected == 2
    again = history.set_enabled(change.steps, 2, True)
    assert again.steps[2]["enabled"] is True and again.first_affected == 2
    # enabling a step that has no flag changes nothing
    assert history.set_enabled(STEPS, 1, True).first_affected == len(STEPS)


def test_remove_and_truncate():
    removed = history.remove_step(STEPS, 1)
    assert ids(removed.steps) == ["s1", "s3", "s4"] and removed.first_affected == 1
    kept = history.truncate(STEPS, 2)
    assert ids(kept.steps) == ["s1", "s2"] and kept.first_affected == 2 and not kept.changed
    assert history.truncate(STEPS, 0).steps == []


@pytest.mark.parametrize("call", [
    lambda: history.insert_step(STEPS, 5, {"function": "x"}),
    lambda: history.insert_step(STEPS, -1, {"function": "x"}),
    lambda: history.replace_step(STEPS, 4, {"function": "x"}),
    lambda: history.move_step(STEPS, 0, 4),
    lambda: history.move_step(STEPS, True, 1),
    lambda: history.set_enabled(STEPS, 9, False),
    lambda: history.set_enabled(STEPS, 0, "no"),
    lambda: history.remove_step([], 0),
    lambda: history.truncate(STEPS, 5),
    lambda: history.insert_step(STEPS, 0, {"kwargs": {}}),
    lambda: history.insert_step(STEPS, 0, "drop_duplicates"),
    lambda: history.replace_step(STEPS, 0, {"function": "sort_rows", "args": "x"}),
])
def test_invalid_edits_raise_history_error(call):
    with pytest.raises(HistoryError):
        call()


def test_history_error_is_a_value_error():
    assert issubclass(HistoryError, ValueError)


@pytest.mark.parametrize("old, new, expected", [
    (STEPS, STEPS, 4),
    (STEPS, STEPS[:2], 2),
    (STEPS[:2], STEPS, 2),
    ([], STEPS, 0),
    (STEPS, [dict(STEPS[0], id="other")] + STEPS[1:], 4),  # ids are not compared
    (STEPS, [dict(STEPS[0], enabled=True)] + STEPS[1:], 4),  # enabled defaults to True
    (STEPS, [STEPS[0], dict(STEPS[1], enabled=False)] + STEPS[2:], 1),
])
def test_first_difference(old, new, expected):
    assert history.first_difference(old, new) == expected


# ---------------------------------------------------------------------------
# Reproducibility: resuming from first_affected == running everything again
# ---------------------------------------------------------------------------

def _state(engine, steps, until=None):
    return run_steps(Broom(frame(engine)), steps, until=until)


EDITS = [
    ("insert", lambda s: history.insert_step(s, 2, {"function": "drop_duplicates", "kwargs": {"subset": ["group"]}})),
    ("replace", lambda s: history.replace_step(s, 1, {"function": "filter_rows", "kwargs": {"where": "amount > 6"}})),
    ("move", lambda s: history.move_step(s, 3, 1)),
    ("disable", lambda s: history.set_enabled(s, 2, False)),
    ("remove", lambda s: history.remove_step(s, 1)),
    ("truncate", lambda s: history.truncate(s, 2)),
]


@pytest.mark.parametrize("engine", ["pandas", "polars"])
@pytest.mark.parametrize("name, edit", EDITS, ids=[name for name, _ in EDITS])
def test_resuming_from_first_affected_matches_a_full_rebuild(engine, name, edit):
    change = edit(STEPS)
    # state kept from before the edit, valid up to first_affected
    kept = _state(engine, STEPS, until=change.first_affected)
    resumed = run_steps(kept, change.steps, start=change.first_affected)
    rebuilt = _state(engine, change.steps)

    assert resumed.engine == engine
    pd.testing.assert_frame_equal(resumed.to_pandas(), rebuilt.to_pandas())
    enabled = [s["function"] for s in change.steps if s.get("enabled", True)]
    assert [h["function"] for h in resumed.get_history()] == enabled


@pytest.mark.parametrize("engine", ["pandas", "polars"])
def test_disabling_then_enabling_gives_the_original_state(engine):
    original = _state(engine, STEPS).to_pandas()
    disabled = history.set_enabled(STEPS, 1, False).steps
    assert len(_state(engine, disabled).to_pandas()) == 12  # filter skipped
    enabled = history.set_enabled(disabled, 1, True).steps
    pd.testing.assert_frame_equal(_state(engine, enabled).to_pandas(), original)


def test_moving_a_step_back_and_forth_gives_the_original_state():
    original = _state("pandas", STEPS).to_pandas()
    moved = history.move_step(STEPS, 0, 3).steps
    back = history.move_step(moved, 3, 0).steps
    assert ids(back) == ids(STEPS)
    pd.testing.assert_frame_equal(_state("pandas", back).to_pandas(), original)
