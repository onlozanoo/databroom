# databroom/core/execution.py
"""
Execution helpers for interfaces that keep a dataset's steps outside a
:class:`~databroom.core.broom.Broom` (for example the Databroom GUI, which
stores them in a project manifest).

- :func:`run_steps` rebuilds a state by running a list of steps in order,
  honouring ``enabled`` and optionally stopping before a given step.
- :func:`preview_step` runs one operation on the first rows of the current data
  without touching the Broom, so an interface can show its effect immediately
  and run it on the full data only when the user applies it.

Steps use the pipeline v2 step shape (``{"function", "args", "kwargs"}``) plus an
optional ``"enabled"`` flag (default ``True``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from databroom.core import engine as eng
from databroom.core import registry
from databroom.core.broom import Broom
from databroom.core.pipeline_io import clean_step

DEFAULT_SAMPLE_ROWS = 1000


class StepExecutionError(ValueError):
    """A step could not run. ``index`` is its 0-based position in the list given."""

    def __init__(self, index: int, function: str, message: str):
        super().__init__(f"Step {index + 1} ({function}): {message}")
        self.index = index
        self.function = function
        self.message = message


def _step_parts(index: int, step: Mapping[str, Any]):
    if not isinstance(step, Mapping) or not isinstance(step.get("function"), str):
        raise StepExecutionError(index, "?", "a step must be an object with a 'function' name")
    function = step["function"]
    if not registry.exists(function):
        raise StepExecutionError(index, function, f"Operation '{function}' is not available")
    args = step.get("args") or []
    kwargs = step.get("kwargs") or {}
    if not isinstance(args, (list, tuple)) or not isinstance(kwargs, Mapping):
        raise StepExecutionError(index, function, "'args' must be a list and 'kwargs' an object")
    return function, list(args), dict(kwargs)


def run_steps(broom: Broom, steps: Sequence[Mapping[str, Any]], until: Optional[int] = None) -> Broom:
    """
    Run ``steps`` in order on ``broom`` (each one is recorded in its history).

    Args:
        broom: the Broom to transform, usually freshly loaded from the source.
        steps: pipeline v2 steps; a step with ``"enabled": False`` is skipped.
        until: run only ``steps[:until]`` (slice semantics: ``0`` runs nothing,
            ``None`` runs every step).

    Raises:
        StepExecutionError: a step is malformed, unknown or fails; ``index``
            tells which one. Steps before it have already been applied.

    Returns:
        ``broom``, for chaining.
    """
    selected = list(steps) if until is None else list(steps)[:until]
    for index, step in enumerate(selected):
        if isinstance(step, Mapping) and step.get("enabled", True) is False:
            continue
        function, args, kwargs = _step_parts(index, step)
        try:
            broom.apply(function, *args, **kwargs)
        except Exception as exc:  # validation (OperationError, TypeError) or engine errors
            raise StepExecutionError(index, function, str(exc)) from exc
    return broom


@dataclass
class StepPreview:
    """Result of :func:`preview_step`."""

    df: Any                     # result on the sample (pandas or polars, like the input)
    step: Dict[str, Any]        # normalized, reproducible step (pipeline v2 shape)
    total_rows: int             # rows of the data the preview was taken from
    sample_rows: int            # rows actually used for the preview
    row_local: bool             # OperationSpec.row_local of the operation
    output: Optional[str] = None  # dataset name when the step stores its result (output=...)

    @property
    def sampled(self) -> bool:
        """True when the preview did not use every row."""
        return self.sample_rows < self.total_rows

    @property
    def approximate(self) -> bool:
        """True when the sample may not show what the full run gives for those rows."""
        return self.sampled and not self.row_local


def _source_datasets(broom: Broom):
    """Source (non-derived) datasets of ``broom``, for operations that reference them."""
    registry_ = broom.pipeline.datasets
    return [(alias, registry_.entry(alias)) for alias in registry_.aliases()
            if not registry_.entry(alias).derived]


def preview_step(data, function: str, args: Iterable[Any] = (), kwargs: Optional[Mapping[str, Any]] = None,
                 sample_rows: int = DEFAULT_SAMPLE_ROWS) -> StepPreview:
    """
    Run one operation on the first ``sample_rows`` rows of ``data`` without
    changing it or recording anything.

    Args:
        data: a Broom (its current state and source datasets are used) or a
            pandas / polars DataFrame.
        function, args, kwargs: the operation and its parameters, validated
            exactly as :meth:`Broom.apply` would.
        sample_rows: number of leading rows to use (>= 1).

    Raises:
        registry.OperationError / ValueError: unknown operation or invalid
            parameters; any error raised by the operation itself.
    """
    if sample_rows < 1:
        raise ValueError("sample_rows must be >= 1")
    if not registry.exists(function):
        raise registry.OperationError(f"Operation '{function}' is not available")
    spec = registry.get(function)

    df = data.get_df() if isinstance(data, Broom) else data
    eng.ensure_dataframe(df)
    total_rows = eng.shape(df)[0]
    sample = eng.copy_df(eng.head(df, sample_rows))

    preview = Broom(sample)
    if isinstance(data, Broom):
        for alias, entry in _source_datasets(data):
            preview.pipeline.datasets.add(alias, entry.df, source=entry.source)
    preview.apply(function, *list(args), **dict(kwargs or {}))

    record = preview.get_history()[-1]
    output = (record.get("kwargs") or {}).get("output")
    result = preview.get_dataset(output) if output else preview.get_df()
    return StepPreview(
        df=result,
        step=clean_step(record),
        total_rows=total_rows,
        sample_rows=eng.shape(sample)[0],
        row_local=spec.row_local,
        output=output,
    )


__all__: List[str] = ["DEFAULT_SAMPLE_ROWS", "StepExecutionError", "StepPreview", "preview_step", "run_steps"]
