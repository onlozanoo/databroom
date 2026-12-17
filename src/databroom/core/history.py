# databroom/core/history.py
"""
Editing a dataset's linear history as a list of steps.

Interfaces that keep the steps outside a :class:`~databroom.core.broom.Broom`
(for example the Databroom GUI, which stores them in a project manifest) use
these functions to insert, replace, move, enable / disable or remove a step.
They never change the list they are given: each one returns a
:class:`HistoryChange` with a new list and the index of the first step whose
result may differ, so the caller knows which computed states are still valid
(the states after ``steps[:first_affected]``) and from where to run again
(:func:`databroom.core.execution.run_steps` with ``start=``).

Steps use the pipeline v2 step shape (``{"function", "args", "kwargs"}``) plus
an optional ``"enabled"`` flag (default ``True``). Any other key a caller keeps
on a step (an id, a label...) is preserved and ignored when comparing steps.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Sequence

Step = Dict[str, Any]


class HistoryError(ValueError):
    """A history edit refers to a step that does not exist or gives an invalid step."""


@dataclass(frozen=True)
class HistoryChange:
    """Result of a history edit."""

    steps: List[Step]      # the new list of steps (copies; the input list is left as it was)
    first_affected: int    # states after steps[:first_affected] are unchanged; == len(steps) if nothing changed

    @property
    def changed(self) -> bool:
        return self.first_affected < len(self.steps)


def _effective(step: Mapping[str, Any]) -> tuple:
    """The part of a step that decides its result (``function``, ``args``, ``kwargs``, ``enabled``)."""
    return (
        step.get("function"),
        list(step.get("args") or []),
        dict(step.get("kwargs") or {}),
        step.get("enabled", True) is not False,
    )


def first_difference(old: Sequence[Mapping[str, Any]], new: Sequence[Mapping[str, Any]]) -> int:
    """
    Index of the first step at which ``old`` and ``new`` may give a different
    state. Only ``function``, ``args``, ``kwargs`` and ``enabled`` are
    compared. Returns ``len(new)`` when every state of ``new`` is also a state
    of ``old`` (identical lists, or ``new`` only drops trailing steps).
    """
    for index, (a, b) in enumerate(zip(old, new)):
        if _effective(a) != _effective(b):
            return index
    return len(old) if len(new) > len(old) else len(new)


def _check_step(step: Any) -> Step:
    if not isinstance(step, Mapping) or not isinstance(step.get("function"), str) or not step["function"]:
        raise HistoryError("A step must be an object with a 'function' name")
    if not isinstance(step.get("args", []), (list, tuple)) or not isinstance(step.get("kwargs", {}), Mapping):
        raise HistoryError("'args' must be a list and 'kwargs' an object")
    return copy.deepcopy(dict(step))


def _check_index(steps: Sequence[Any], index: int, *, inserting: bool = False) -> None:
    upper = len(steps) if inserting else len(steps) - 1
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index <= upper:
        if inserting:
            raise HistoryError(f"Position {index!r} is outside the history (0..{upper})")
        raise HistoryError(f"Step {index!r} does not exist (the history has {len(steps)} steps)")


def _change(old: Sequence[Mapping[str, Any]], new: List[Step]) -> HistoryChange:
    return HistoryChange(steps=new, first_affected=first_difference(old, new))


def _copy(steps: Sequence[Mapping[str, Any]]) -> List[Step]:
    return [copy.deepcopy(dict(step)) for step in steps]


def insert_step(steps: Sequence[Mapping[str, Any]], index: int, step: Mapping[str, Any]) -> HistoryChange:
    """Insert ``step`` so that it becomes ``steps[index]`` (``index == len(steps)`` appends)."""
    _check_index(steps, index, inserting=True)
    new = _copy(steps)
    new.insert(index, _check_step(step))
    return HistoryChange(steps=new, first_affected=index)


def replace_step(steps: Sequence[Mapping[str, Any]], index: int, step: Mapping[str, Any]) -> HistoryChange:
    """
    Give ``steps[index]`` the ``function``, ``args`` and ``kwargs`` of ``step``
    (for example after editing its parameters). The other keys of the existing
    step (``enabled``, an id...) are kept unless ``step`` sets them.
    """
    _check_index(steps, index)
    given = _check_step(step)
    new = _copy(steps)
    given.setdefault("args", [])
    given.setdefault("kwargs", {})
    new[index].update(given)
    return _change(steps, new)


def move_step(steps: Sequence[Mapping[str, Any]], index: int, to: int) -> HistoryChange:
    """Move ``steps[index]`` so that it ends up at position ``to``."""
    _check_index(steps, index)
    _check_index(steps, to)
    new = _copy(steps)
    new.insert(to, new.pop(index))
    return _change(steps, new)


def set_enabled(steps: Sequence[Mapping[str, Any]], index: int, enabled: bool) -> HistoryChange:
    """Enable or disable ``steps[index]``; a disabled step is kept but not run."""
    _check_index(steps, index)
    if not isinstance(enabled, bool):
        raise HistoryError("'enabled' must be true or false")
    new = _copy(steps)
    new[index]["enabled"] = enabled
    return _change(steps, new)


def remove_step(steps: Sequence[Mapping[str, Any]], index: int) -> HistoryChange:
    """Remove ``steps[index]``."""
    _check_index(steps, index)
    new = _copy(steps)
    del new[index]
    return HistoryChange(steps=new, first_affected=index)


def truncate(steps: Sequence[Mapping[str, Any]], count: int) -> HistoryChange:
    """Keep only the first ``count`` steps (for example to replace the steps after an earlier state)."""
    _check_index(steps, count, inserting=True)
    return HistoryChange(steps=_copy(steps[:count]), first_affected=count)


__all__: List[str] = [
    "HistoryChange",
    "HistoryError",
    "first_difference",
    "insert_step",
    "move_step",
    "remove_step",
    "replace_step",
    "set_enabled",
    "truncate",
]
