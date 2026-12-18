# databroom/core/execution.py
"""
Execution helpers for interfaces that keep a dataset's steps outside a
:class:`~databroom.core.broom.Broom` (for example the Databroom GUI, which
stores them in a project manifest).

- :func:`run_steps` rebuilds a state by running a list of steps in order,
  honouring ``enabled``, optionally starting from an already computed state
  and stopping before a given step.
- :func:`check_steps` tells, step by step, whether a list of steps still runs
  (for example after a step was edited, moved or disabled) and which columns
  each one leaves, without changing the data.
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


def _is_disabled(step: Any) -> bool:
    return isinstance(step, Mapping) and step.get("enabled", True) is False


def _run_one(broom: Broom, index: int, step: Mapping[str, Any]) -> None:
    function, args, kwargs = _step_parts(index, step)
    try:
        broom.apply(function, *args, **kwargs)
    except Exception as exc:  # validation (OperationError, TypeError) or engine errors
        raise StepExecutionError(index, function, str(exc)) from exc


def register_datasets(broom: Broom, datasets: Optional[Mapping[str, Any]]) -> Broom:
    """
    Register named datasets on ``broom`` for the steps that reference them
    (``join(other=...)``, ``concat(others=...)``, ``reconcile(other=...)``).

    Each value is a DataFrame (pandas or polars), a file path, a snapshot
    (:class:`databroom.core.snapshots.SnapshotInfo`) or a source mapping
    ``{"path", "file_type"?, "read_options"?, "sha256"?}`` as in the
    ``datasets`` section of a pipeline. A ``sha256`` is checked before the
    file is read. An alias already registered is replaced.

    Raises:
        OperationError: invalid alias, missing or changed file.
    """
    from databroom.core.snapshots import SnapshotInfo

    registry_ = broom.pipeline.datasets
    for alias, value in (datasets or {}).items():
        if isinstance(value, SnapshotInfo):
            value = value.source()
        if isinstance(value, Mapping):
            options = dict(value.get("read_options") or {})
            options.pop("trust_pickle", None)  # never granted by data
            if not isinstance(value.get("path"), str):
                raise registry.OperationError(f"Dataset '{alias}': a source needs a 'path'")
            registry_.load(alias, value["path"], file_type=value.get("file_type"),
                           engine=eng.detect_backend(broom.get_df()), sha256=value.get("sha256"), **options)
        elif isinstance(value, (str, bytes)) or hasattr(value, "__fspath__"):
            broom.add_dataset(alias, value)
        else:
            registry_.add(alias, value)
    return broom


def run_steps(broom: Broom, steps: Sequence[Mapping[str, Any]], until: Optional[int] = None,
              start: int = 0, datasets: Optional[Mapping[str, Any]] = None) -> Broom:
    """
    Run ``steps`` in order on ``broom`` (each one is recorded in its history).

    Args:
        broom: the Broom to transform: freshly loaded from the source, or
            already holding the state after ``steps[:start]``.
        steps: pipeline v2 steps; a step with ``"enabled": False`` is skipped.
        until: run only up to ``steps[:until]`` (slice semantics: ``0`` runs
            nothing, ``None`` runs every step).
        start: index of the first step to run (``0`` by default). Use it to
            resume from a state computed earlier, for example the state that
            :class:`databroom.core.history.HistoryChange.first_affected` says
            is still valid. The caller is responsible for ``broom`` holding
            that state.
        datasets: named datasets the steps reference, registered first (see
            :func:`register_datasets`).

    Raises:
        StepExecutionError: a step is malformed, unknown or fails; ``index``
            tells which one (its position in ``steps``). Steps before it have
            already been applied.
        ValueError: ``start`` is negative.

    Returns:
        ``broom``, for chaining.
    """
    if not isinstance(start, int) or isinstance(start, bool) or start < 0:
        raise ValueError("start must be an integer >= 0")
    if datasets:
        register_datasets(broom, datasets)
    selected = list(steps) if until is None else list(steps)[:until]
    for index in range(start, len(selected)):
        if not _is_disabled(selected[index]):
            _run_one(broom, index, selected[index])
    return broom


# Status of a step in a :func:`check_steps` report
OK = "ok"
ERROR = "error"
DISABLED = "disabled"
NOT_RUN = "not_run"


@dataclass
class StepCheck:
    """How one step of a list behaves (see :func:`check_steps`)."""

    index: int
    function: Optional[str]
    status: str                               # "ok", "error", "disabled" or "not_run"
    message: Optional[str] = None             # error message (English) when status == "error"
    columns: Optional[List[Dict[str, str]]] = None  # [{"name", "dtype"}] after the step (ok / disabled)

    def to_dict(self) -> Dict[str, Any]:
        return {"index": self.index, "function": self.function, "status": self.status,
                "message": self.message, "columns": self.columns}


@dataclass
class StepsCheck:
    """Result of :func:`check_steps`."""

    steps: List[StepCheck]
    total_rows: int          # rows of the data the check started from
    sample_rows: int         # rows actually used

    @property
    def ok(self) -> bool:
        return self.first_error is None

    @property
    def first_error(self) -> Optional[int]:
        """Index of the first failing step, or ``None``."""
        return next((check.index for check in self.steps if check.status == ERROR), None)

    @property
    def sampled(self) -> bool:
        """True when the check did not use every row: a step may still fail (or pass) on the full data."""
        return self.sample_rows < self.total_rows

    def to_dict(self) -> Dict[str, Any]:
        return {"ok": self.ok, "first_error": self.first_error, "total_rows": self.total_rows,
                "sample_rows": self.sample_rows, "sampled": self.sampled,
                "steps": [check.to_dict() for check in self.steps]}


def _schema(df) -> List[Dict[str, str]]:
    return [{"name": str(name), "dtype": str(dtype)} for name, dtype in zip(eng.columns(df), df.dtypes)]


def check_steps(data, steps: Sequence[Mapping[str, Any]], start: int = 0,
                sample_rows: Optional[int] = DEFAULT_SAMPLE_ROWS) -> StepsCheck:
    """
    Run ``steps[start:]`` on a copy of the first rows of ``data`` and report,
    for each step, whether it runs and which columns it leaves. ``data`` is
    never changed and nothing is recorded.

    Running stops at the first failing step, exactly like :func:`run_steps`:
    that step is reported as ``"error"`` (with its message) and the steps after
    it as ``"not_run"``. Disabled steps are reported as ``"disabled"`` and keep
    the columns of the step before them. A failing step is only reported; it
    is never removed or changed.

    Args:
        data: a Broom (its current state and source datasets are used) or a
            pandas / polars DataFrame, holding the state after ``steps[:start]``.
        steps: pipeline v2 steps.
        start: index of the first step to check; the steps before it are not
            reported.
        sample_rows: number of leading rows to use (>= 1), or ``None`` to use
            every row. On a sample a step that depends on the values may
            behave differently on the full data (see :attr:`StepsCheck.sampled`).
    """
    if sample_rows is not None and sample_rows < 1:
        raise ValueError("sample_rows must be >= 1 or None")
    if not isinstance(start, int) or isinstance(start, bool) or start < 0:
        raise ValueError("start must be an integer >= 0")

    df = data.get_df() if isinstance(data, Broom) else data
    eng.ensure_dataframe(df)
    total_rows = eng.shape(df)[0]
    sample = eng.copy_df(df if sample_rows is None else eng.head(df, sample_rows))
    work = Broom(sample)
    if isinstance(data, Broom):
        for alias, entry in _source_datasets(data):
            work.pipeline.datasets.add(alias, entry.df, source=entry.source)

    checks: List[StepCheck] = []
    failed = False
    steps = list(steps)
    for index in range(start, len(steps)):
        step = steps[index]
        function = step.get("function") if isinstance(step, Mapping) else None
        if failed:
            checks.append(StepCheck(index, function, NOT_RUN))
        elif _is_disabled(step):
            checks.append(StepCheck(index, function, DISABLED, columns=_schema(work.get_df())))
        else:
            try:
                _run_one(work, index, step)
            except StepExecutionError as exc:
                failed = True
                checks.append(StepCheck(index, exc.function if exc.function != "?" else function,
                                        ERROR, message=exc.message))
            else:
                checks.append(StepCheck(index, function, OK, columns=_schema(work.get_df())))
    return StepsCheck(steps=checks, total_rows=total_rows, sample_rows=eng.shape(sample)[0])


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


__all__: List[str] = [
    "DEFAULT_SAMPLE_ROWS",
    "DISABLED",
    "ERROR",
    "NOT_RUN",
    "OK",
    "StepCheck",
    "StepExecutionError",
    "StepPreview",
    "StepsCheck",
    "check_steps",
    "preview_step",
    "run_steps",
]
